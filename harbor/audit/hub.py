# Copied from harbor-framework/terminal-bench, leaderboard/src/leaderboard/core/hub.py
# at commit 8d13a232511b6eb7ce4e2b68ec0decd53df72cc5, under the Apache License 2.0
# (harbor/audit/LICENSE). Changed for DataAgentBench (DAB); see git history.
"""hub: shared low-level access to a submission's jobs and trials.

A job is a link to a job on the Harbor Hub (or its bare UUID), or the path of
a local job folder (harbor/jobs/<time>), which gives the same records from the
job's files, so that a run can be checked before it is uploaded.

  * hub_json / hub_job_trials -- the `harbor hub` CLI (job show, job trials)
  * job_config / job_trials   -- a job's config and its trials' rows, from the
                                 Hub or a local job folder
  * trial_detail              -- one trial's full record (config, task digest,
                                 rewards, trajectory)
  * dab_commit                -- the DAB commit a job or trial ran from
                                 (harbor/run.py records it; harbor/digests.py
                                 gives its tasks' digests)
"""

from __future__ import annotations

import asyncio
import json
import re
import subprocess
import sys
from pathlib import Path
from uuid import UUID

_ANSI = re.compile(r"\x1b\[[0-9;]*m")

# DAB's tasks are generated locally, not taken from the Harbor registry, so a
# trial names no dataset; filtering is anchored to DAB's task names instead
# (e.g. agnews-query1), and the static check's task digests prove they are
# DAB's tasks.
TASK_NAME = re.compile(r"[a-z0-9_]+-query[0-9]+")

# Base URL for human-facing hub links (trial pages, judge jobs, the
# leaderboard). API access does not go through this -- harbor resolves its own
# Supabase URL.
HUB_URL = "https://hub.harborframework.com"

# A job on the Hub: its link, or its bare UUID.
HUB_JOB = re.compile(rf"({re.escape(HUB_URL)}/jobs/)?[0-9a-f]{{8}}(-[0-9a-f]{{4}}){{3}}-[0-9a-f]{{12}}")


DOWNLOADS = 8  # trials that download_trials downloads at once


def is_local(link: str) -> bool:
    """True for the path of a local job folder, False for a Hub link or UUID."""
    return Path(link).is_dir()


def job_uuid(link: str) -> str:
    """Extract the job UUID from a hub link or a bare UUID."""
    return link.rstrip("/").split("/")[-1]


def job_id(link: str) -> str | None:
    """The job's id: from the Hub link, or from a local job's result.json."""
    if not is_local(link):
        return job_uuid(link)
    result = Path(link) / "result.json"
    return json.loads(result.read_text()).get("id") if result.is_file() else None


def hub_json(cmd_args: list[str]) -> dict:
    """Run `harbor hub <args> --json` and return the parsed response."""
    try:
        proc = subprocess.run(
            ["harbor", "hub", *cmd_args, "--json"],
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        sys.exit("`harbor` CLI not found; install it to query the Hub.")
    if proc.returncode != 0:
        error = proc.stderr.strip() or proc.stdout.strip()
        sys.exit(f"`harbor hub {' '.join(cmd_args)}` failed:\n{error}")
    # harbor colorizes --json output even when captured; strip ANSI codes.
    return json.loads(_ANSI.sub("", proc.stdout))


def hub_job_trials(uuid: str, page_size: int = 500) -> list[dict]:
    """Page through the latest-attempt trials of a job (metadata only)."""
    items: list[dict] = []
    page = 1
    while True:
        d = hub_json(
            ["job", "trials", uuid, "--limit", str(page_size), "--page", str(page)]
        )
        items.extend(d.get("items", []))
        if page >= d.get("total_pages", 1):
            break
        page += 1
    return items


def trial_model(trial: dict) -> str | None:
    """Full 'provider/model' id for a bulk trial row. The rows store the
    provider and bare model name split; job configs and submissions use the
    joined id (e.g. 'openai/gpt-5.5'), so join here for exact comparison.
    A missing or 'unknown' provider (an agent that didn't report one) joins
    to the bare model name, matching configs that name the model without a
    provider (e.g. 'glm-5.1')."""
    provider, name = trial.get("model_provider"), trial.get("model_name")
    if not provider or provider == "unknown":
        return name
    return f"{provider}/{name}"


def submission_trials(submission: dict) -> list[dict]:
    """Bulk trial metadata for a submission: every latest-attempt trial of its
    source_jobs on a DAB task matching the submission's source_filter (agent,
    agent version, model). Shared by static_analysis (checks + metrics) and
    clone_trials, so what is checked is exactly what gets cloned."""
    sf = submission["source_filter"]
    return [
        t
        for link in submission["source_jobs"]
        for t in job_trials(link)
        if TASK_NAME.fullmatch(t.get("task_name") or "")
        and t.get("agent_name") == sf["agent"]
        and t.get("agent_version") == sf["agent_version"]
        and trial_model(t) == sf["model_name"]
    ]


def download_trial(trial_id: str, into: Path) -> Path | None:
    """Download a Hub trial (`harbor hub trial download`) into a folder of its
    own under `into`; its folder, or None if the download failed."""
    into.mkdir(parents=True, exist_ok=True)
    done = subprocess.run(["harbor", "hub", "trial", "download", trial_id, "-o", str(into)],
                          capture_output=True, text=True)
    return _trial_folder(trial_id, into) if done.returncode == 0 else None


def _trial_folder(trial_id: str, into: Path) -> Path | None:
    """The folder under `into` that holds this trial, or None."""
    return next((p for p in into.iterdir() if (p / "result.json").exists()
                 and json.loads((p / "result.json").read_text()).get("id") == trial_id), None)


def download_trials(trial_ids: list[str], into: Path) -> dict[str, Path | None]:
    """Download many Hub trials; each one's folder, under `into`/<its id>, or
    None if its download failed. It uses Harbor's own downloader in this
    process: download_trial starts `harbor` for each trial, which takes longer
    than the download."""
    from harbor.download.downloader import Downloader

    async def download_all() -> list[Path | None]:
        downloader, limit = Downloader(), asyncio.Semaphore(DOWNLOADS)

        async def one(trial_id: str) -> Path | None:
            folder = into / trial_id
            folder.mkdir(parents=True, exist_ok=True)
            async with limit:
                try:
                    await downloader.download_trial(UUID(trial_id), folder)
                except Exception as exc:  # noqa: BLE001 -- the caller decides what a lost trial means
                    print(f"could not download trial {trial_id}: {type(exc).__name__}", file=sys.stderr)
                    return None
            return _trial_folder(trial_id, folder)

        return await asyncio.gather(*map(one, trial_ids))

    return dict(zip(trial_ids, asyncio.run(download_all())))


def dab_commit(config: dict) -> str | None:
    """The DAB commit a job or trial config ran from (DAB_COMMIT, which
    harbor/run.py passes to the verifier), or None."""
    return ((config.get("verifier") or {}).get("env") or {}).get("DAB_COMMIT")


# ---------------------------------------------------------------------------
# A job from the Hub or from a local job folder
# ---------------------------------------------------------------------------


def job_config(link: str) -> dict:
    """The job's config.json."""
    if is_local(link):
        return json.loads((Path(link) / "config.json").read_text())
    return hub_json(["job", "show", job_uuid(link)]).get("config", {})


def job_trials(link: str) -> list[dict]:
    """The job's trial rows, in the Hub's bulk format (see local_trial_rows)."""
    if is_local(link):
        return local_trial_rows(Path(link))
    return hub_job_trials(job_uuid(link))


def local_trial_rows(job_dir: Path) -> list[dict]:
    """The Hub's bulk trial rows, made from a local job folder's trial
    result.json files. `_dir` keeps the trial's folder, for trial_detail."""
    rows = []
    for result_file in sorted(job_dir.glob("*/result.json")):
        r = json.loads(result_file.read_text())
        info = r.get("agent_info") or {}
        model = info.get("model_info") or {}
        usage = r.get("agent_result") or {}
        rows.append({
            "id": r.get("id"),
            "job_id": (r.get("config") or {}).get("job_id"),
            "task_name": r.get("task_name"),
            "source": r.get("source"),
            "reward": ((r.get("verifier_result") or {}).get("rewards") or {}).get("reward"),
            # As the Hub's rows: each reward key under evals (DAB's verifier
            # writes reward and unsure).
            "evals": {k: {"metrics": [{k: v}]}
                      for k, v in (((r.get("verifier_result") or {}).get("rewards")) or {}).items()},
            "agent_name": info.get("name"),
            "agent_version": info.get("version"),
            "model_provider": model.get("provider"),
            "model_name": model.get("name"),
            "error_type": (r.get("exception_info") or {}).get("exception_type"),
            "input_tokens": usage.get("n_input_tokens"),
            "cache_tokens": usage.get("n_cache_tokens"),
            "output_tokens": usage.get("n_output_tokens"),
            "cost_usd": usage.get("cost_usd"),
            "started_at": r.get("started_at"),
            "finished_at": r.get("finished_at"),
            "_dir": str(result_file.parent),
        })
    return rows


def local_trial_detail(row: dict) -> dict:
    """The Hub's trial-detail payload, made from a local trial folder: its own
    config, the task digest Harbor recorded in the job's lock.json, its
    rewards, and its ATIF trajectory, if any."""
    trial_dir = Path(row["_dir"])
    result = json.loads((trial_dir / "result.json").read_text())
    lock = json.loads((trial_dir.parent / "lock.json").read_text())
    task = next((t["task"] for t in lock.get("trials", [])
                 if (t.get("task") or {}).get("name") == result.get("task_name")), {})
    trajectory = trial_dir / "agent" / "trajectory.json"
    return {
        "task_name": result.get("task_name"),
        "config": json.loads((trial_dir / "config.json").read_text()),
        "lock": {"task": task},
        "verifier_result": result.get("verifier_result"),
        "trajectory_path": str(trajectory) if trajectory.is_file() else None,
    }
