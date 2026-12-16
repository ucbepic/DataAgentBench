# Copied from harbor-framework/terminal-bench, leaderboard/src/leaderboard/flows/filter.py
# at commit 8d13a232511b6eb7ce4e2b68ec0decd53df72cc5, under the Apache License 2.0
# (harbor/audit/LICENSE). Changed for DataAgentBench (DAB); see git history.
"""filter: split Hub jobs' agents into leaderboard submission files.

Input:  one or more Harbor Hub job links (or bare job UUIDs).
Output: one JSON file per unique (agent, agent_version, model_name,
        reasoning_effort) in submissions/harbor/, named
        <date>-<model>-<reasoning_effort>-<agent>.json.

Each file records `source_jobs`, `source_filter`, and an empty `metadata`
block for display_metadata to fill. Trial ids and metrics are re-derived /
computed downstream (in CI).

Only trials of DAB tasks count. Data comes from `harbor hub job show <uuid>
--json` (config.agents gives the reasoning_effort; the job's finished_at
gives the file name's date) plus the job's bulk trial listing (`harbor hub
job trials`), which carries the agent version the job config doesn't.
Metadata only -- no trial content is downloaded.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "audit"))
from hub import HUB_URL, TASK_NAME, hub_job_trials, hub_json, is_local, job_uuid, trial_model  # noqa: E402

DEFAULT_SUBMISSIONS_DIR = Path(__file__).resolve().parents[2] / "submissions" / "harbor"


def job_link(link: str) -> str:
    """The job's Hub link, from a link or a bare UUID."""
    if is_local(link):
        sys.exit(f"{link} is a local job folder; upload it first (python harbor/upload.py {link}) "
                 "and pass the Hub link it prints")
    return f"{HUB_URL}/jobs/{job_uuid(link)}"


def job_filter_keys(uuid: str) -> tuple[list[tuple], str | None]:
    """Return this job's (agent, agent_version, model_name, reasoning_effort)
    keys + date.

    agent / agent_version / model_name come from the job's bulk trial rows
    (the job config doesn't carry the agent version); reasoning_effort comes
    from the config.agents entry matching the trial's agent + model. Exits if
    the job ran no DAB task.
    """
    overview = hub_json(["job", "show", uuid])
    finished_at = overview.get("finished_at")
    efforts = {
        (a.get("name"), a.get("model_name")): (a.get("kwargs") or {}).get(
            "reasoning_effort"
        )
        for a in overview.get("config", {}).get("agents", [])
    }
    keys: list[tuple] = []
    trial_times: list[str] = []
    for t in hub_job_trials(uuid):
        if not TASK_NAME.fullmatch(t.get("task_name") or ""):
            continue
        agent, model_name = t.get("agent_name"), trial_model(t)
        key = (
            agent,
            t.get("agent_version"),
            model_name,
            efforts.get((agent, model_name)),
        )
        if key not in keys:
            keys.append(key)
        ts = t.get("finished_at") or t.get("started_at")
        if ts:
            trial_times.append(ts)
    if not keys:
        sys.exit(f"job {uuid} ran no DAB task")
    # Job-level finished_at can be null on interrupted/re-uploaded jobs; fall
    # back to the latest per-trial timestamp so the date stays a real date.
    if not finished_at and trial_times:
        finished_at = max(trial_times)
    return keys, finished_at


def _slug(value: str | None) -> str:
    """Filename-safe slug: lowercase, non-alphanumerics -> hyphens."""
    text = (value or "none").lower()
    out = "".join(c if c.isalnum() else "-" for c in text)
    return "-".join(filter(None, out.split("-")))  # collapse repeats


def filter_jobs(links: list[str], submissions_dir: Path = DEFAULT_SUBMISSIONS_DIR) -> list[Path]:
    """Write one submission JSON per (agent, agent version, model, effort) key
    across the given job links. Returns the written paths (input to the next
    flow step)."""
    # source_jobs[key] = links that contributed; dates[key] = job finish times.
    source_jobs: dict[tuple, list[str]] = defaultdict(list)
    dates: dict[tuple, list[str]] = defaultdict(list)
    for link in map(job_link, links):
        keys, finished_at = job_filter_keys(job_uuid(link))
        for key in keys:
            if link not in source_jobs[key]:
                source_jobs[key].append(link)
            if finished_at:
                dates[key].append(finished_at)

    submissions_dir.mkdir(parents=True, exist_ok=True)

    print(
        f"{len(source_jobs)} submission(s) created in {submissions_dir}/:",
        file=sys.stderr,
    )
    written: list[Path] = []
    for key, job_links in sorted(
        source_jobs.items(), key=lambda kv: tuple(x or "" for x in kv[0])
    ):
        agent, agent_version, model_name, reasoning_effort = key
        # Filename date = latest contributing job's finish date (YYYY-MM-DD).
        date = max(dates[key])[:10] if dates[key] else "unknown"
        row = {
            "source_jobs": job_links,
            "source_filter": {
                "agent": agent,
                "agent_version": agent_version,
                "model_name": model_name,
                "reasoning_effort": reasoning_effort,
            },
            # Filled by display_metadata (the submitter's answers).
            "metadata": {
                "agent": None,
                "team": None,
                "team_url": None,
                "description": None,
                "date": None,
            },
            # Written by /apply, with each answer's final reward from /eval
            # and links to the audit and eval reports.
            "metrics": None,
        }
        filename = f"{date}-{_slug(model_name)}-{_slug(reasoning_effort)}-{_slug(agent)}.json"
        path = submissions_dir / filename
        path.write_text(json.dumps(row, indent=2) + "\n")
        written.append(path)
        print(f"  {filename}", file=sys.stderr)

    return written
