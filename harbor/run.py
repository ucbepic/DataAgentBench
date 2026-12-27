"""Run DataAgentBench (DAB) queries in Harbor with one command.

A harbor task is a single query in DAB.
Picks the queries; runs `harbor run` on them with your agent; and
deletes the generated task folders afterwards.
Results are in harbor/jobs.

Examples (run from the repo root):
    # Claude Code on two cve queries, without database description or hints
    python harbor/run.py --tasks cve/1 cve/3 -- -a claude-code -m <provider/model>

    # your own agent on all agnews queries, with description and hints,
    # 5 trials per query
    python harbor/run.py --tasks agnews --description --hints \\
        -- --agent-import-path my_pkg.agent:MyAgent -m <provider/model> -k 5

--tasks format: a space-separated list; each item is either
    DATASET      every query of the dataset, in any letter case    e.g. agnews, yelp
    DATASET/N    only query N                                      e.g. cve/3, yelp/1
Items can be mixed: --tasks yelp cve/3 cve/1. Use --all to run all queries.

Options after -- go to `harbor run` unchanged, such as the agent (-a, or
--agent-import-path for your own agent class), the model (-m) and the number of
trials per query (--n-attempts, short -k). See `harbor run --help`.
Two defaults differ from Harbor's: tasks run one at a time (-n 1), and results
go to harbor/jobs (-o harbor/jobs). Pass -n or -o after -- to change them.
"""

from __future__ import annotations

import argparse
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import adapter  # noqa: E402

DEFAULT_JOBS_DIR = adapter.HARBOR_DIR / "jobs"
# `harbor run` options run.py sets unless they are given after --.
DEFAULTS = {("-n", "--n-concurrent"): "1", ("-o", "--jobs-dir"): str(DEFAULT_JOBS_DIR)}
# Generated tasks hold hard links to the dataset files, so they must sit on the
# same disk as the repo; harbor/tasks/ is inside the repo and ignored by git.
RUNS_DIR = adapter.DEFAULT_OUTPUT_DIR


def parse_tasks(specs: list[str]) -> dict[str, list[int] | None]:
    """["cve/1", "cve/3", "usaspending"] -> {"cve": [1, 3], "usaspending": None}"""
    selection: dict[str, list[int] | None] = {}
    for spec in specs:
        name, _, query = spec.partition("/")
        dataset = adapter.resolve_dataset(name)
        if not query:
            selection[dataset] = None  # the whole dataset
            continue
        number = query.removeprefix("query")
        if not number.isdigit():
            raise ValueError(f"bad task {spec!r}: use dataset or dataset/N, e.g. cve/3")
        if dataset in selection and selection[dataset] is None:
            continue  # the whole dataset is already selected
        selection.setdefault(dataset, []).append(int(number))
    return selection


def option_value(args: list[str], names: tuple[str, ...]) -> str | None:
    """Value of an option in a `harbor run` argument list, given as
    `-o x`, `--jobs-dir x` or `--jobs-dir=x`; None if it is absent."""
    for i, arg in enumerate(args):
        if arg in names and i + 1 < len(args):
            return args[i + 1]
        for name in names:
            if name.startswith("--") and arg.startswith(name + "="):
                return arg.split("=", 1)[1]
    return None


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    # Everything after a bare -- goes to `harbor run` unchanged.
    harbor_extra: list[str] = []
    if "--" in argv:
        split = argv.index("--")
        argv, harbor_extra = argv[:split], argv[split + 1:]

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--tasks", nargs="+", metavar="TASK",
                       help="a space-separated list; each item is DATASET (every query of the "
                            "dataset, in any letter case; e.g. agnews, yelp) or DATASET/N (only "
                            "query N; e.g. cve/3, yelp/1). Items can be mixed: --tasks yelp cve/3 cve/1")
    which.add_argument("--all", action="store_true", help="run all DAB queries")
    adapter.add_instruction_flags(parser)  # --description, --hints; the query is always included
    parser.add_argument("--agent-timeout", type=float, default=3600.0,
                        help="agent time limit per task, in seconds (default: 3600)")
    parser.add_argument("--keep-tasks", action="store_true",
                        help="keep the generated task folders after the run")
    parser.add_argument("--dry-run", action="store_true",
                        help="generate the tasks and print the harbor command without running it")
    args = parser.parse_args(argv)
    if option_value(harbor_extra, ("-p", "--path")) is not None:
        parser.error("do not pass -p/--path after --: run.py sets it to the generated tasks")

    try:
        if args.all:
            selection = {d: None for d in adapter.dab_datasets()}
        else:
            selection = parse_tasks(args.tasks)
    except ValueError as e:
        parser.error(str(e))

    size = sum(adapter.dataset_size_bytes(d) for d in selection)
    print(f"datasets: {', '.join(selection)} ({human_size(size)} of database files to build)")

    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix="run-", dir=RUNS_DIR))
    ran = False
    try:
        try:
            mode = adapter.instruction_mode(args.description, args.hints)
            tasks = adapter.generate_tasks(selection, mode, run_dir, args.agent_timeout)
        except ValueError as e:
            parser.error(str(e))
        print(f"generated {len(tasks)} task(s) ({mode}) in {run_dir}")

        command = ["harbor", "run", "-p", str(run_dir)]
        for names, value in DEFAULTS.items():
            if option_value(harbor_extra, names) is None:
                command += [names[0], value]
        command += harbor_extra
        print("running:", shlex.join(command))
        if args.dry_run:
            return 0
        if shutil.which("harbor") is None:
            print("harbor is not installed or not on PATH", file=sys.stderr)
            return 1
        ran = True
        return subprocess.run(command).returncode
    finally:
        if args.keep_tasks or args.dry_run:
            print(f"kept the generated tasks in {run_dir}")
        else:
            shutil.rmtree(run_dir, ignore_errors=True)
        if ran:
            # Harbor can leave replaced builds behind as untagged images; delete DAB's.
            if shutil.which("docker"):
                subprocess.run(["docker", "image", "prune", "-f", "--filter", "label=dab.task"],
                               stdout=subprocess.DEVNULL)
            print(f"results: {option_value(harbor_extra, ('-o', '--jobs-dir')) or DEFAULT_JOBS_DIR}")
            print("tip: `docker builder prune -f` clears Docker's build cache after runs")


if __name__ == "__main__":
    sys.exit(main())
