"""Generate Harbor tasks from DataAgentBench (DAB) queries.

Each DAB query becomes one Harbor task folder:

    <output-dir>/<instruction-mode>/<dataset>-query<N>/
        task.toml          Harbor settings: timeouts, network, healthcheck
        instruction.md     harbor/template/instruction.md, filled with the DAB prompt
                           (described below) and the list of databases of the query's dataset
        environment/       Dockerfile (Postgres and MongoDB, loaded at build time) and
                           docker-compose.yaml (SQLite and DuckDB files, mounted
                           read-only from the repo)
        tests/             the judge, run by Harbor only after the agent finishes:
                           the LLM judge (eval/) and the query's question, or,
                           with --judge non-llm, the query's unchanged
                           validate.py and ground_truth.csv; it writes
                           reward.json and result.json (see template/verify.py)
        solution/solve.sh  oracle: writes the ground-truth answer (TODO: replace with
                           code that computes it from the databases)

Two flags choose which DAB prompt the agent sees:
    (no flags)               query.json                     (query)
    --description            + db_description.txt           (query+description)
    --hints                  + db_description_withhint.txt  (query+hints)
    --description --hints    + both                         (query+description+hints)

More flags choose the judge:
    --judge llm|non-llm                 the LLM judge ensemble (default; see
                                        eval/eval.py) or the query's validate.py
    --ensemble judge/model:trials,...   default decision/gpt-6-luna:2,generation/claude-sonnet-5-5:2
The task passes the API keys the ensemble needs from your shell to the verifier.
Claude models use your Claude Code subscription when CLAUDE_CODE_OAUTH_TOKEN
is set (made once with `claude setup-token`; the image then gets Claude Code),
or else API credit when ANTHROPIC_API_KEY is set.

Nothing in the query folders is changed. All databases run inside the task
container. Every task allows network access, as run_agent.py does.

Usage (from the repo root):
    python harbor/adapter.py --datasets cve --description   # writes harbor/tasks/query+description/
    python harbor/adapter.py                         # all datasets, query-only DAB prompt
    harbor run -p harbor/tasks/query+description/cve-query1 -a oracle
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import os
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
HARBOR_DIR = REPO_ROOT / "harbor"
sys.path.insert(0, str(REPO_ROOT))
from eval import eval as judge  # noqa: E402  (the LLM judge, copied into each task)
TEMPLATE_DIR = HARBOR_DIR / "template"
DEFAULT_OUTPUT_DIR = HARBOR_DIR / "tasks"

# Versions match environment.yaml, which run_agent.py uses.
DUCKDB_VERSION = "1.3.1"
PYTHON_PACKAGES = {
    "base": ["pandas==2.3.0", "pyarrow==22.0.0"],
    "duckdb": [f"duckdb=={DUCKDB_VERSION}"],
    "postgres": ["psycopg2-binary==2.9.9", "sqlalchemy==2.0.41"],
    "mongo": ["pymongo==4.13.2"],
}
# Database servers: the versions DAB v1.0 used (DOCUMENTATION.md, Setup Databases).
# PostgreSQL 17.7 is no longer in the main PGDG repository, so it comes from its archive.
POSTGRES_VERSION = "17.7-3.pgdg24.04+1"
MONGO_VERSION = "8.2.1"
MONGO_REPO_SERIES = "8.2"
MONGO_KEY_SERIES = "8.0"  # MongoDB signs its 8.2 packages with the 8.0 release key

INSTRUCTION_MODES = ["query", "query+description", "query+hints", "query+description+hints"]
ANSWER_FILE = "/app/answer.txt"


@dataclass
class Database:
    logical_name: str
    db_type: str
    source: Path  # file, .sql file or dump folder in the repo
    db_name: str | None = None  # Postgres or Mongo database name


# ---------------------------------------------------------------------------
# Reading DAB
# ---------------------------------------------------------------------------


def dab_datasets() -> list[str]:
    """Dataset names as run_agent.py lists them, so the two runners stay in sync."""
    tree = ast.parse((REPO_ROOT / "run_agent.py").read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "DATASET_LIST" for t in node.targets
        ):
            return list(ast.literal_eval(node.value))
    raise RuntimeError("DATASET_LIST not found in run_agent.py")


def read_databases(dataset_dir: Path) -> list[Database]:
    config = yaml.safe_load((dataset_dir / "db_config.yaml").read_text())
    databases = []
    for logical_name, client in config["db_clients"].items():
        db_type = client["db_type"]
        if db_type in ("sqlite", "duckdb"):
            databases.append(Database(logical_name, db_type, dataset_dir / client["db_path"]))
        elif db_type == "postgres":
            databases.append(
                Database(logical_name, db_type, dataset_dir / client["sql_file"], client["db_name"])
            )
        elif db_type == "mongo":
            databases.append(
                Database(logical_name, db_type, dataset_dir / client["dump_folder"], client["db_name"])
            )
        else:
            raise ValueError(f"{dataset_dir.name}: unsupported db_type {db_type!r}")
    for db in databases:
        if not db.source.exists():
            raise FileNotFoundError(f"{dataset_dir.name}/{db.logical_name}: {db.source} not found")
    file_names = [db.source.name for db in databases if db.db_type in ("sqlite", "duckdb")]
    if len(file_names) != len(set(file_names)):
        raise ValueError(f"{dataset_dir.name}: two database files share a name: {file_names}")
    return databases


def query_ids(dataset_dir: Path) -> list[int]:
    ids = []
    for path in dataset_dir.glob("query*/query.json"):
        suffix = path.parent.name.removeprefix("query")
        if suffix.isdigit():
            ids.append(int(suffix))
    return sorted(ids)


def load_oracle_renderer():
    """Reuse the ground-truth renderer the validator tests already check against."""
    path = REPO_ROOT / "tests" / "test_validators.py"
    spec = importlib.util.spec_from_file_location("dab_test_validators", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.render_ground_truth


# ---------------------------------------------------------------------------
# Writing one task
# ---------------------------------------------------------------------------


def engines(databases: list[Database]) -> set[str]:
    return {db.db_type for db in databases}


def databases_yaml(databases: list[Database]) -> str:
    """Where each database is. Logical names are left out: they come from the
    description, so the block is the same in every instruction mode."""
    entries = []
    for db in databases:
        if db.db_type in ("sqlite", "duckdb"):
            entries.append({"engine": db.db_type, "path": f"/app/data/{db.source.name}",
                            "read_only": True})
        elif db.db_type == "postgres":
            entries.append({"engine": "postgresql", "host": "localhost", "port": 5432,
                            "user": "postgres", "database": db.db_name})
        else:
            entries.append({"engine": "mongodb", "host": "localhost", "port": 27017,
                            "database": db.db_name})
    return yaml.safe_dump({"databases": entries}, sort_keys=False).strip()


# Every db_description.txt opens with these two sentences, e.g.
#   "You are working with four databases to solve this query.
#
#    Here are the descriptions of these four databases:"
# They are dropped under Harbor; the per-database descriptions that follow are kept as is.
DESCRIPTION_INTRO = re.compile(
    r"\AYou are working with [^\n]+ to solve this query\.[ \t]*\n\s*\n"
    r"Here are the descriptions of these [^\n]+:[ \t]*\n\s*"
)


def description_body(db_description: str, dataset: str) -> str:
    body, n = DESCRIPTION_INTRO.subn("", db_description.strip(), count=1)
    if n != 1:
        raise ValueError(f"{dataset}: db_description.txt does not start with the expected two sentences")
    return body.strip()


def instruction_md(mode: str, query: str, db_description: str, hints: str,
                   databases: list[Database]) -> str:
    """Fill harbor/template/instruction.md.

    The DAB parts come from the repo files: the query, the description without its
    two opening sentences (see description_body), and the hints, which keep the
    "HINTS:" header their file starts with. The rest of the template is the only
    text Harbor adds; run_agent.py does not need it, because its tools resolve
    database names and collect the answer.

    A paragraph that is only {description} or {hints} is dropped when the mode
    leaves that part out.
    """
    values = {
        "query": query.strip(),
        "databases": databases_yaml(databases),
        "description": db_description if "description" in mode else "",
        "answer_file": ANSWER_FILE,
        "hints": hints.strip() if "hints" in mode else "",
    }
    template = (TEMPLATE_DIR / "instruction.md").read_text().strip()
    pattern = re.compile(r"\{(" + "|".join(map(re.escape, values)) + r")\}")
    paragraphs = []
    for paragraph in template.split("\n\n"):
        if paragraph in ("{description}", "{hints}") and not values[paragraph[1:-1]]:
            continue
        paragraphs.append(pattern.sub(lambda m: values[m.group(1)], paragraph))
    return "\n\n".join(paragraphs) + "\n"


def judge_settings(judge_kind: str = "llm", ensemble: str = judge.ENSEMBLE) -> tuple[dict[str, str], bool]:
    """Return (verifier environment, whether the image needs Claude Code).

    judge_kind "non-llm" needs neither keys nor Claude Code. For "llm", the
    environment names the ensemble and passes each key the ensemble's models
    need from the host as "${KEY}", which Harbor fills in from your shell.
    Claude models are paid as judge.claude_auth() decides from your shell:
    the subscription passes only CLAUDE_CODE_OAUTH_TOKEN (and the image needs
    Claude Code), API credit only ANTHROPIC_API_KEY, so the verifier decides
    the same way. Raises ValueError on a bad judge or ensemble.
    """
    if judge_kind == "non-llm":
        return {"DAB_JUDGE": "non-llm"}, False
    if judge_kind != "llm":
        raise ValueError(f"unknown judge {judge_kind!r}: use llm or non-llm")
    env = {"DAB_JUDGE": "llm", "DAB_ENSEMBLE": ensemble}
    needs_claude_code = False
    for kind, model, _ in judge.parse_ensemble(ensemble):
        url, key_env = judge.endpoint(kind, model)
        if key_env:
            env[key_env] = "${" + key_env + "}"
        if url == judge.CLAUDE_CODE:
            needs_claude_code = True
            env["CLAUDE_CODE_OAUTH_TOKEN"] = "${CLAUDE_CODE_OAUTH_TOKEN}"
    return env, needs_claude_code


def task_toml(dataset: str, query_id: int, mode: str, agent_timeout: float, used: set[str],
              verifier_env: dict[str, str]) -> str:
    env_lines = "\n".join(f"{k} = {json.dumps(v)}" for k, v in verifier_env.items())
    return f"""schema_version = "1.3"

[metadata]
benchmark = "DataAgentBench"
dataset = "{dataset}"
query = "query{query_id}"
instruction_mode = "{mode}"
engines = {json.dumps(sorted(used))}

[agent]
timeout_sec = {agent_timeout:.1f}

[verifier]
timeout_sec = 600.0

# The LLM judge's settings and keys, filled in from your shell by Harbor.
[verifier.env]
{env_lines}

[environment]
network_mode = "public"
build_timeout_sec = 3600.0

# Starts the databases and waits until they answer, before the agent starts.
[environment.healthcheck]
command = "/opt/dab/start-dbs.sh"
timeout_sec = 120.0
retries = 3
"""


def dockerfile(databases: list[Database], claude_code: bool = False) -> str:
    used = engines(databases)
    apt = ["ca-certificates", "curl", "gnupg", "unzip", "python3", "python3-venv", "sqlite3"]
    packages = list(PYTHON_PACKAGES["base"])
    for engine in ("duckdb", "postgres", "mongo"):
        if engine in used:
            packages += PYTHON_PACKAGES[engine]

    lines = [
        "# syntax=docker/dockerfile:1",
        "# Generated by harbor/adapter.py. Do not edit; regenerate instead.",
        "FROM ubuntu:24.04",
        "LABEL dab.task=1",  # run.py deletes leftover images by this label
        "ENV DEBIAN_FRONTEND=noninteractive",
        "",
        "RUN apt-get update \\",
        f"    && apt-get install -y --no-install-recommends {' '.join(apt)} \\",
        "    && rm -rf /var/lib/apt/lists/*",
    ]
    if "postgres" in used:
        lines += [
            "",
            f"# PostgreSQL {POSTGRES_VERSION} server and client, from the PGDG archive",
            "RUN curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc \\",
            "      | gpg --dearmor -o /usr/share/keyrings/pgdg.gpg \\",
            '    && echo "deb [ signed-by=/usr/share/keyrings/pgdg.gpg ]'
            ' https://apt-archive.postgresql.org/pub/repos/apt noble-pgdg-archive main" \\',
            "      > /etc/apt/sources.list.d/pgdg-archive.list \\",
            "    && apt-get update \\",
            "    && apt-get install -y --no-install-recommends \\",
            f"         postgresql-17={POSTGRES_VERSION} postgresql-client-17={POSTGRES_VERSION} \\",
            "    && rm -rf /var/lib/apt/lists/*",
        ]
    if "mongo" in used:
        lines += [
            "",
            f"# MongoDB {MONGO_VERSION} server, plus its shell and mongorestore",
            f"RUN curl -fsSL https://www.mongodb.org/static/pgp/server-{MONGO_KEY_SERIES}.asc \\",
            "      | gpg --dearmor -o /usr/share/keyrings/mongodb-server.gpg \\",
            '    && echo "deb [ arch=amd64,arm64 signed-by=/usr/share/keyrings/mongodb-server.gpg ]'
            f' https://repo.mongodb.org/apt/ubuntu noble/mongodb-org/{MONGO_REPO_SERIES} multiverse" \\',
            "      > /etc/apt/sources.list.d/mongodb-org.list \\",
            "    && apt-get update \\",
            "    && apt-get install -y --no-install-recommends \\",
            f"         mongodb-org-server={MONGO_VERSION} mongodb-mongosh mongodb-database-tools \\",
            "    && rm -rf /var/lib/apt/lists/*",
        ]
    if "duckdb" in used:
        lines += [
            "",
            "# DuckDB command-line tool, same version as the Python package",
            "RUN arch=$(dpkg --print-architecture) \\",
            f"    && curl -fsSL -o /tmp/duckdb.zip https://github.com/duckdb/duckdb/releases/download/v{DUCKDB_VERSION}/duckdb_cli-linux-${{arch}}.zip \\",
            "    && unzip -q /tmp/duckdb.zip -d /usr/local/bin \\",
            "    && rm /tmp/duckdb.zip",
        ]
    lines += [
        "",
        "RUN python3 -m venv /opt/venv \\",
        f"    && /opt/venv/bin/pip install --no-cache-dir {' '.join(packages)}",
        "ENV PATH=/opt/venv/bin:$PATH",
        "",
        "# SQLite and DuckDB files are not copied: docker-compose.yaml mounts them",
        "# read-only from the repo at /app/data/.",
        "RUN mkdir -p /app/data",
        "",
        "COPY dab/start-dbs.sh dab/load-dbs.sh /opt/dab/",
    ]
    if used & {"postgres", "mongo"}:
        lines += [
            "# Load Postgres and MongoDB at build time via a bind mount so the dumps",
            "# are never baked into an image layer.",
            "RUN --mount=type=bind,source=dab/load,target=/opt/dab/load "
            "chmod +x /opt/dab/*.sh && /opt/dab/load-dbs.sh",
        ]
    else:
        lines.append("RUN chmod +x /opt/dab/*.sh")
    lines += [
        "",
    ]
    if claude_code:
        # Last, so the database layers above stay cached either way.
        lines += [
            "# Claude Code, for the judge's Claude models on a Claude Code subscription",
            "RUN curl -fsSL https://claude.ai/install.sh | bash \\",
            "    && ln -sf /root/.local/bin/claude /usr/local/bin/claude",
            "",
        ]
    lines += [
        "WORKDIR /app",
        "",
    ]
    return "\n".join(lines)


def compose_yaml(databases: list[Database]) -> str:
    """Mount the SQLite and DuckDB files read-only at /app/data/, as run_agent.py
    opens them in place and read-only. Harbor merges this file into its own
    docker-compose setup for the task container ("main")."""
    mounts = [f"{db.source.resolve()}:/app/data/{db.source.name}:ro"
              for db in databases if db.db_type in ("sqlite", "duckdb")]
    return yaml.safe_dump({"services": {"main": {"volumes": mounts}}}, sort_keys=False)


PG_VERSION_LINE = "PG_VERSION=$(ls /usr/lib/postgresql | sort -V | tail -n 1)"


def start_dbs_sh(used: set[str]) -> str:
    lines = [
        "#!/bin/bash",
        "# Start this task's database servers if they are not running, then wait until",
        "# they answer. Harbor runs it as the healthcheck before the agent starts, and",
        "# load-dbs.sh runs it at build time. Safe to run more than once.",
        "set -u",
    ]
    checks = []
    if "postgres" in used:
        lines += [
            PG_VERSION_LINE,
            "if ! pg_isready -h localhost -p 5432 -q; then",
            '  pg_ctlcluster "$PG_VERSION" main start',
            "fi",
        ]
        checks.append("pg_isready -h localhost -p 5432 -q || ok=0")
    if "mongo" in used:
        mongo_ping = "mongosh --quiet mongodb://localhost:27017 --eval 'db.runCommand({ping: 1}).ok' >/dev/null 2>&1"
        lines += [
            f"if ! {mongo_ping}; then",
            "  mkdir -p /var/lib/mongodb /var/log/mongodb",
            "  mongod --fork --dbpath /var/lib/mongodb --logpath /var/log/mongodb/mongod.log \\",
            "    --bind_ip 127.0.0.1 --port 27017 >/dev/null",
            "fi",
        ]
        checks.append(f"{mongo_ping} || ok=0")
    if not checks:
        lines.append("exit 0")
        return "\n".join(lines) + "\n"
    lines += [
        "for _ in $(seq 1 60); do",
        "  ok=1",
        *[f"  {c}" for c in checks],
        '  if [ "$ok" = 1 ]; then exit 0; fi',
        "  sleep 1",
        "done",
        'echo "databases did not become ready" >&2',
        "exit 1",
    ]
    return "\n".join(lines) + "\n"


def load_dbs_sh(databases: list[Database]) -> str:
    """Load Postgres and Mongo the same way common_scaffold/tools/db_utils does."""
    used = engines(databases)
    lines = ["#!/bin/bash", "# Build-time only: load the dumps into the database servers.", "set -euo pipefail"]
    if "postgres" in used:
        lines += [
            PG_VERSION_LINE,
            'if [ ! -d "/etc/postgresql/$PG_VERSION/main" ]; then pg_createcluster "$PG_VERSION" main; fi',
            "# Local connections need no password, as in a default developer install.",
            "sed -i -E 's/(peer|scram-sha-256|md5)\\s*$/trust/' \"/etc/postgresql/$PG_VERSION/main/pg_hba.conf\"",
        ]
    lines.append("/opt/dab/start-dbs.sh")
    for db in databases:
        if db.db_type == "postgres":
            # Same settings as postgres_utils.load_db: UTF8, C collation, template0.
            # Unlike it, psql stops at the first SQL error, which fails the image build.
            lines += [
                f'createdb -h localhost -U postgres -E UTF8 --locale=C -T template0 "{db.db_name}"',
                f'PGCLIENTENCODING=UTF8 psql -v ON_ERROR_STOP=1 -h localhost -U postgres -d "{db.db_name}" -q '
                f'-f "/opt/dab/load/postgres/{db.source.name}" >/dev/null',
            ]
        elif db.db_type == "mongo":
            lines.append(
                f'mongorestore --quiet --nsInclude="{db.db_name}.*" "/opt/dab/load/mongo/{db.db_name}"'
            )
    if "postgres" in used:
        lines.append('pg_ctlcluster "$PG_VERSION" main stop')
    if "mongo" in used:
        lines.append("mongod --shutdown --dbpath /var/lib/mongodb")
    return "\n".join(lines) + "\n"


def link_or_copy(src: Path, dst: Path) -> None:
    """Hard-link when possible, so 104 tasks do not take 104 copies of the data."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def link_tree(src: Path, dst: Path) -> None:
    for path in src.rglob("*"):
        if path.is_file():
            link_or_copy(path, dst / path.relative_to(src))


def write_executable(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


def oracle_sh(answer: str) -> str:
    marker = "DAB_ORACLE_ANSWER"
    if marker in answer:
        raise ValueError("oracle answer contains the heredoc marker")
    return (
        "#!/bin/bash\n"
        "# Oracle: write an answer the query's validator accepts.\n"
        f"cat > {ANSWER_FILE} <<'{marker}'\n{answer}\n{marker}\n"
    )


def write_task(
    task_dir: Path,
    dataset: str,
    query_id: int,
    databases: list[Database],
    mode: str,
    db_description: str,
    hints: str,
    agent_timeout: float,
    render_oracle,
    verifier_env: dict[str, str],
    claude_code: bool,
) -> None:
    dataset_dir = REPO_ROOT / f"query_{dataset}"
    query_dir = dataset_dir / f"query{query_id}"
    query = json.loads((query_dir / "query.json").read_text())
    used = engines(databases)

    task_dir.mkdir(parents=True)
    (task_dir / "instruction.md").write_text(
        instruction_md(mode, query, db_description, hints, databases)
    )
    (task_dir / "task.toml").write_text(task_toml(dataset, query_id, mode, agent_timeout, used, verifier_env))

    env = task_dir / "environment"
    (env / "Dockerfile").parent.mkdir(parents=True)
    (env / "Dockerfile").write_text(dockerfile(databases, claude_code))
    (env / "docker-compose.yaml").write_text(compose_yaml(databases))
    for db in databases:
        if db.db_type == "postgres":
            link_or_copy(db.source, env / "dab" / "load" / "postgres" / db.source.name)
        elif db.db_type == "mongo":
            link_tree(db.source, env / "dab" / "load" / "mongo" / db.db_name)
    write_executable(env / "dab" / "start-dbs.sh", start_dbs_sh(used))
    write_executable(env / "dab" / "load-dbs.sh", load_dbs_sh(databases))

    tests = task_dir / "tests"
    tests.mkdir()
    if verifier_env["DAB_JUDGE"] == "non-llm":
        shutil.copy2(query_dir / "validate.py", tests / "validate.py")
        shutil.copy2(query_dir / "ground_truth.csv", tests / "ground_truth.csv")
        # validate.py files import the shared helper common_scaffold.validate.levenshtein.
        helper = tests / "common_scaffold" / "validate"
        helper.mkdir(parents=True)
        shutil.copy2(REPO_ROOT / "common_scaffold" / "validate" / "levenshtein.py", helper / "levenshtein.py")
    else:
        # The LLM judge reads the repo's layout, with /tests as the repo root:
        # the eval/ package and the query's question.
        shutil.copytree(REPO_ROOT / "eval", tests / "eval",
                        ignore=shutil.ignore_patterns(".env", "__pycache__"))
        (tests / f"query_{dataset}" / f"query{query_id}").mkdir(parents=True)
        shutil.copy2(query_dir / "query.json", tests / f"query_{dataset}" / f"query{query_id}" / "query.json")
    (tests / "qid.txt").write_text(f"{dataset}/{query_id}\n")
    shutil.copy2(TEMPLATE_DIR / "verify.py", tests / "verify.py")
    write_executable(tests / "test.sh", (TEMPLATE_DIR / "test.sh").read_text())

    write_executable(task_dir / "solution" / "solve.sh", oracle_sh(render_oracle(query_dir)))


def add_judge_flags(parser: argparse.ArgumentParser) -> None:
    """--judge and --ensemble, shared by adapter.py and run.py."""
    parser.add_argument("--judge", choices=("llm", "non-llm"), default="llm",
                        help="llm: the LLM judge ensemble (default); non-llm: the query's "
                             "original validate.py, with no keys needed")
    parser.add_argument("--ensemble", default=judge.ENSEMBLE,
                        help=f"with --judge llm: judge/model:trials, comma-separated (default {judge.ENSEMBLE})")


def add_instruction_flags(parser: argparse.ArgumentParser) -> None:
    """--description and --hints, shared by adapter.py and run.py."""
    parser.add_argument("--description", action="store_true",
                        help="add the database description (db_description.txt)")
    parser.add_argument("--hints", action="store_true",
                        help="add the hints (db_description_withhint.txt)")


def instruction_mode(description: bool, hints: bool) -> str:
    """Name of the mode the flags select, e.g. query+description."""
    return "query" + ("+description" if description else "") + ("+hints" if hints else "")


# ---------------------------------------------------------------------------
# Generating a selection of tasks (used by main below and by harbor/run.py)
# ---------------------------------------------------------------------------


def resolve_dataset(name: str) -> str:
    """Map a dataset name in any letter case to its spelling in run_agent.py."""
    by_lower = {d.lower(): d for d in dab_datasets()}
    if name.lower() not in by_lower:
        raise ValueError(f"unknown dataset {name!r}. Choices: {', '.join(by_lower.values())}")
    return by_lower[name.lower()]


def dataset_size_bytes(dataset: str) -> int:
    """Total size of the database files a dataset's tasks are built from."""
    total = 0
    for db in read_databases(REPO_ROOT / f"query_{dataset}"):
        files = [db.source] if db.source.is_file() else [p for p in db.source.rglob("*") if p.is_file()]
        total += sum(p.stat().st_size for p in files)
    return total


def generate_tasks(
    selection: dict[str, list[int] | None],
    mode: str,
    output_dir: Path,
    agent_timeout: float = 3600.0,
    overwrite: bool = False,
    ensemble: str = judge.ENSEMBLE,
    judge_kind: str = "llm",
) -> list[Path]:
    """Write one task folder per selected query into output_dir.

    selection maps a dataset name (as in run_agent.py) to the query numbers to
    generate, or to None for all of its queries. Returns the task folders written.
    """
    if mode not in INSTRUCTION_MODES:
        raise ValueError(f"unknown instruction mode {mode!r}. Choices: {', '.join(INSTRUCTION_MODES)}")
    render_oracle = load_oracle_renderer()
    verifier_env, claude_code = judge_settings(judge_kind, ensemble)
    written = []
    for dataset, wanted in selection.items():
        dataset_dir = REPO_ROOT / f"query_{dataset}"
        databases = read_databases(dataset_dir)
        db_description = description_body((dataset_dir / "db_description.txt").read_text(), dataset)
        hints = (dataset_dir / "db_description_withhint.txt").read_text()
        available = query_ids(dataset_dir)
        missing = sorted(set(wanted or []) - set(available))
        if missing:
            raise ValueError(f"{dataset} has no query {', '.join(map(str, missing))}; it has {available}")

        for query_id in available:
            if wanted is not None and query_id not in wanted:
                continue
            task_dir = output_dir / f"{dataset.lower()}-query{query_id}"
            if task_dir.exists():
                if not overwrite:
                    print(f"skip {task_dir} (exists; pass --overwrite to replace)")
                    continue
                shutil.rmtree(task_dir)
            write_task(task_dir, dataset, query_id, databases, mode,
                       db_description, hints, agent_timeout, render_oracle, verifier_env, claude_code)
            written.append(task_dir)
    return written


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> None:
    all_datasets = dab_datasets()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--datasets", nargs="+", metavar="NAME",
                        help=f"datasets to convert (default: all). Choices: {', '.join(all_datasets)}")
    parser.add_argument("--queries", nargs="+", type=int, metavar="N",
                        help="only these query numbers (default: all)")
    add_instruction_flags(parser)
    add_judge_flags(parser)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR,
                        help="tasks go to <output-dir>/<mode>/, e.g. harbor/tasks/query+description/ "
                             "(default: harbor/tasks)")
    parser.add_argument("--agent-timeout", type=float, default=3600.0,
                        help="agent time limit per task, in seconds (default: 3600)")
    parser.add_argument("--overwrite", action="store_true", help="replace existing task folders")
    args = parser.parse_args(argv)

    try:
        datasets = [resolve_dataset(d) for d in args.datasets] if args.datasets else all_datasets
    except ValueError as e:
        parser.error(str(e))
    mode = instruction_mode(args.description, args.hints)
    output_dir = args.output_dir / mode
    selection = {}
    for d in datasets:
        if args.queries is None:
            selection[d] = None
        else:  # skip numbers a dataset does not have
            available = query_ids(REPO_ROOT / f"query_{d}")
            selection[d] = [q for q in args.queries if q in available]
    try:
        written = generate_tasks(selection, mode, output_dir, args.agent_timeout, args.overwrite,
                                 args.ensemble, args.judge)
    except ValueError as e:
        parser.error(str(e))
    print(f"wrote {len(written)} task(s) to {output_dir}")


if __name__ == "__main__":
    sys.exit(main())
