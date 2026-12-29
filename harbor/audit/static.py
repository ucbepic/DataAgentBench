# Copied from harbor-framework/terminal-bench, leaderboard/src/leaderboard/ci/static_analysis.py
# at commit 8d13a232511b6eb7ce4e2b68ec0decd53df72cc5, under the Apache License 2.0
# (harbor/audit/LICENSE). Changed for DataAgentBench (DAB); see git history.
"""static: run the static checks on a DAB submission and render the report
(a PR comment, in Markdown).

Checks the job configs (timeouts, overrides, extra inputs), the trial count,
and each trial's own config, task digest and trajectory, and renders one row
per check.

A trial's task digest
must equal its task's digest at the DAB commit its job ran from (DAB_COMMIT,
recorded by harbor/run.py), as harbor/digests.py computes it; that commit must
be on DAB's main branch and not older than the task's entry in
min_commits.json. Job and trial access lives in hub.py; metrics in metrics.py.

imported_jobs.json lists the DAB team's nine baselines that ran before DAB had
Harbor tasks. The report says "imported run" in their task digest check, and
only they may have BadTrial trials (scored 0); any other submission with bad
trials is rejected.

A submission JSON names its jobs (Hub links, or local job folders) and which
agent and model to count; --jobs checks local job folders without one, so a
run can be checked before it is uploaded (only an uploaded run counts for the
leaderboard: local files can be edited).

Usage (from the repo root; Hub links need the `harbor` package, so run with
Harbor's Python, e.g. `uv run --with harbor==0.20.0 python ...`):
    python harbor/audit/static.py submission.json
    python harbor/audit/static.py --jobs harbor/jobs/<time> [more job folders]
    python harbor/audit/static.py submission.json --ref my-branch   # testing
Exit code: 0 if all checks pass, 1 otherwise.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

AUDIT_DIR = Path(__file__).resolve().parent
REPO_ROOT = AUDIT_DIR.parent.parent
sys.path.insert(0, str(AUDIT_DIR.parent))  # harbor/: digests.py
sys.path.append(str(REPO_ROOT))  # eval/: the default judge ensemble

import digests  # noqa: E402
from eval.eval import ENSEMBLE, parse_ensemble  # noqa: E402
from hub import (  # noqa: E402
    HUB_JOB,
    dab_commit,
    is_local,
    job_config,
    job_id,
    job_uuid,
    local_trial_detail,
    local_trial_rows,
    submission_trials,
    trial_model,
)
from metrics import is_success, submission_by_task  # noqa: E402
from text import escape  # noqa: E402

# Tasks whose trials must come from this commit of main or a newer one, e.g.
# after a fix that changes results: {"cve-query3": "<commit>"}.
MIN_COMMITS = json.loads((AUDIT_DIR / "min_commits.json").read_text())

# The only jobs that may be imported runs, by Hub job id. Their config sets
# DAB_IMPORTED, and their trials scored 0 by hand have the error type BadTrial.
IMPORTED_JOBS = json.loads((AUDIT_DIR / "imported_jobs.json").read_text())
BAD_TRIAL = "BadTrial"

# In-flight cap for the in-process per-trial detail fetches (network-bound RPCs).
TRIAL_CONCURRENCY = 24
MIN_TRIALS_PER_TASK = 5
N_CHECKS = 14  # on a PR; local job folders have no metadata to check

# What the submitter writes about the submission (harbor/submit.py asks for
# it); team_url is optional.
REQUIRED_METADATA = (
    "agent",
    "team",
    "description",
    "date",
)

# Keys that must be null, per config section. Used for both the job configs and
# each per-trial config (the anti-tampering check), so the two can't diverge.
_MULTIPLIERS = (
    "agent_timeout_multiplier",
    "verifier_timeout_multiplier",
    "agent_setup_timeout_multiplier",
    "environment_build_timeout_multiplier",
)
_AGENT_OVERRIDES = ("override_timeout_sec", "override_setup_timeout_sec", "max_timeout_sec")
_VERIFIER_OVERRIDES = ("override_timeout_sec", "max_timeout_sec")
_ENV_OVERRIDES = ("override_cpus", "override_gpus", "override_memory_mb", "override_storage_mb")


def _section_overrides(section: dict, keys: tuple[str, ...], prefix: str = "") -> list[str]:
    """Failure strings for any forbidden keys set on a config section."""
    return [f"{prefix}{k}={section.get(k)}" for k in keys if section.get(k) is not None]


@dataclass
class Check:
    name: str
    passed: bool
    message: str = ""


@dataclass
class Result:
    checks: list[Check] = field(default_factory=list)
    prompt_mode: str = ""

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks)


def matching_agent(config: dict, sf: dict) -> dict | None:
    """The config.agents entry matching source_filter (recreates the filter).

    The config carries no agent version, so match on agent + model +
    reasoning effort (the version is checked trial-side, via the
    source_filter join)."""
    for a in config.get("agents", []):
        if (
            a.get("name") == sf["agent"]
            and a.get("model_name") == sf["model_name"]
            and (a.get("kwargs") or {}).get("reasoning_effort") == sf["reasoning_effort"]
        ):
            return a
    return None


def _timeout_multiplier_ok(value) -> bool:
    """Default (None) and 1.0 are both the canonical no-stretch setting."""
    return value is None or value == 1.0


def trial_config_failures(config: dict) -> list[str]:
    """Per-trial config checks (config.agent is a single agent here)."""
    fails: list[str] = []
    if not _timeout_multiplier_ok(config.get("timeout_multiplier")):
        fails.append(f"timeout_multiplier={config.get('timeout_multiplier')}")
    fails += _section_overrides(config, _MULTIPLIERS)
    fails += _section_overrides(config.get("agent") or {}, _AGENT_OVERRIDES, "agent.")
    fails += _section_overrides(config.get("verifier") or {}, _VERIFIER_OVERRIDES, "verifier.")
    fails += _section_overrides(config.get("environment") or {}, _ENV_OVERRIDES, "environment.")
    fails += extra_inputs(config)
    return fails


def extra_inputs(config: dict) -> list[str]:
    """Failure strings for files a job adds to the task (DAB): extra mounts,
    docker-compose files or instructions could give the agent the answers."""
    env = config.get("environment") or {}
    fails = [f"environment.{k}" for k in ("mounts", "extra_docker_compose") if env.get(k)]
    if config.get("extra_instruction_paths"):
        fails.append("extra_instruction_paths")
    return fails


def is_ancestor(older: str, newer: str) -> bool:
    """True if commit `older` is `newer` or one of its ancestors."""
    return digests.git("merge-base", "--is-ancestor", older, newer).returncode == 0


def uses_default_judge(config: dict) -> bool:
    """True if the trial's verifier ran the default LLM judge ensemble (the
    same judge models and trials, in any order); its verdicts are then used
    as they are, and other trials are re-judged with it."""
    env = (config.get("verifier") or {}).get("env") or {}
    if env.get("DAB_JUDGE", "llm") != "llm":
        return False
    try:
        return sorted(parse_ensemble(env.get("DAB_ENSEMBLE") or ENSEMBLE)) == sorted(parse_ensemble(ENSEMBLE))
    except ValueError:
        return False


def _summarize(bad: list[str], total: int) -> str:
    """'N/total bad (most common reason)' -- '' if none."""
    if not bad:
        return ""
    reason, _ = Counter(bad).most_common(1)[0]
    return f"{len(bad)}/{total} bad ({reason})"


def _detail_reward(payload: dict):
    """Reward from a trial-detail payload (verifier_result.rewards.reward)."""
    rewards = ((payload.get("verifier_result") or {}).get("rewards")) or {}
    return rewards.get("reward")


def _trial_msgs(payload: dict, digests_at: dict[str, dict | str]) -> tuple[str, str, str, str]:
    """(config, task-digest, trajectory) failure msgs for one trial ('' =
    clean), and the prompt mode its digest matched.

    digests_at maps each DAB commit of the submission to its tasks' digests
    ({prompt mode: {task: digest}}, from harbor/digests.py), or to the reason
    it has none (not on main). Trajectory is required only for rewarded
    trials -- /audit can only score those, and a pass with no ATIF trajectory
    can't be audited for reward hacking. Failed/errored trials often
    legitimately have none.
    """
    config = payload.get("config")
    if not isinstance(config, dict):
        return "missing config", "missing config", "missing config", ""
    cfg_fails = trial_config_failures(config)
    cfg_msg = cfg_fails[0] if cfg_fails else ""

    task = config.get("task") or {}
    lock_task = ((payload.get("lock") or {}).get("task")) or {}
    name = payload.get("task_name") or task.get("name")
    ref = task.get("ref") or lock_task.get("digest")
    commit = dab_commit(config)
    expected = digests_at.get(commit) if commit else "no DAB_COMMIT recorded"
    mode = ""
    if isinstance(expected, str):
        dig_msg = expected
    elif not any(name in tasks for tasks in expected.values()):
        dig_msg = f"{name} not in DAB"
    else:
        mode = next((m for m, tasks in expected.items() if tasks.get(name) == ref), "")
        if not mode:
            dig_msg = f"{name} digest mismatch (a changed task)"
        elif name in MIN_COMMITS and not is_ancestor(MIN_COMMITS[name], commit):
            dig_msg = f"{name} older than its minimum commit (min_commits.json)"
        else:
            dig_msg = ""

    traj_msg = ""
    if is_success(_detail_reward(payload)) and not payload.get("trajectory_path"):
        traj_msg = "missing trajectory_path"
    return cfg_msg, dig_msg, traj_msg, mode


async def _check_trials(
    trials: list[dict], digests_at: dict[str, dict | str],
) -> list[tuple[str, str, str, str]]:
    """Fetch each trial detail (from the Hub, concurrently, or from its local
    folder) and return _trial_msgs per trial."""
    sem = asyncio.Semaphore(TRIAL_CONCURRENCY)
    client = None
    if any("_dir" not in t for t in trials):
        from harbor.hub.client import HubClient

        client = HubClient()

    async def one(trial: dict) -> tuple[str, str, str, str]:
        async with sem:
            try:
                if "_dir" in trial:
                    payload = local_trial_detail(trial)
                else:
                    payload = (await client.get_trial_detail(trial["id"])).raw
            except Exception as exc:  # noqa: BLE001 -- surface, don't crash the run
                msg = f"fetch failed: {type(exc).__name__}"
                # Leave trajectory "" -- cfg/digest already fail the trial;
                # don't inflate the trajectory check with fetch noise.
                return msg, msg, "", ""
        return _trial_msgs(payload, digests_at)

    return await asyncio.gather(*(one(t) for t in trials))


def commit_digests(commits: set[str], ref: str) -> dict[str, dict | str]:
    """{commit: its tasks' digests, or why it has none}, each computed once."""
    out: dict[str, dict | str] = {}
    for commit in sorted(commits):
        try:
            out[commit] = digests.digests_at(commit, ref)
        except ValueError as exc:
            out[commit] = str(exc)
    return out


def prompt_mode(submission: dict, ref: str = "origin/main") -> str:
    """The prompt mode of the submission's first trial, such as query+hints
    ('' if its task digest matches none). run checks that every trial has it."""
    trials = submission_trials(submission)[:1]
    commits = {dab_commit(job_config(link)) for link in submission["source_jobs"]} - {None}
    return asyncio.run(_check_trials(trials, commit_digests(commits, ref)))[0][3] if trials else ""


def imported_job(jobs: list[str], configs: dict[str, dict]) -> tuple[dict | None, str]:
    """(the submission's entry in imported_jobs.json, or None; the rule for
    imported runs that it breaks, or '')."""
    entries = [e for link in jobs if (e := IMPORTED_JOBS.get(job_id(link)))]
    if entries and len(jobs) > 1:
        return None, "an imported job must be the submission's only job"
    marked = any(((c.get("verifier") or {}).get("env") or {}).get("DAB_IMPORTED") for c in configs.values())
    if marked and not entries:
        return None, "marked DAB_IMPORTED, but not in imported_jobs.json"
    return (entries[0] if entries else None), ""


def _agent_override_msg(agent: dict) -> str:
    return ", ".join(_section_overrides(agent, _AGENT_OVERRIDES))


class _LocalSubmission(dict):
    """Submission built by local_submission() for --jobs (never from JSON)."""


def source_jobs_error(submission: dict) -> str:
    """Why the submission's source_jobs cannot be read, or ''. Only --jobs may
    name local folders: from a PR, nothing but a Hub job reaches `harbor`."""
    jobs = submission.get("source_jobs")
    if not isinstance(jobs, list) or not jobs:
        return "source_jobs is empty"
    if isinstance(submission, _LocalSubmission):
        return ""
    bad = [link for link in jobs if not isinstance(link, str) or not HUB_JOB.fullmatch(link)]
    if bad:
        return f"not a Harbor Hub job link: {bad[0]}"
    if len(set(map(job_uuid, jobs))) < len(jobs):  # its trials would count twice
        return "a job is listed twice"
    return ""


def run(
    submission: dict,
    *,
    per_trial: bool = True,
    ref: str = "origin/main",
    on_check: Callable[[int, int], None] | None = None,
) -> Result:
    """Run the checks, in order; on_check(done, total) is called after each."""
    res = Result()
    local = isinstance(submission, _LocalSubmission)

    def check(name: str, problem: str = "") -> None:
        res.checks.append(Check(name, not problem, problem))
        if on_check:
            on_check(len(res.checks), N_CHECKS - local)

    jobs_msg = source_jobs_error(submission)
    check("Valid source_jobs", jobs_msg)
    if jobs_msg:
        return res
    sf, jobs = submission["source_filter"], submission["source_jobs"]

    configs = {link: job_config(link) for link in jobs}
    agents = {link: matching_agent(c, sf) for link, c in configs.items()}
    check("Valid source_filter", "" if all(agents.values()) else "no matching agent in job config")

    if not local:
        md = submission.get("metadata") or {}
        missing_md = [f for f in REQUIRED_METADATA if not md.get(f)]
        check("Valid metadata", "missing " + ", ".join(missing_md) if missing_md else "")

    # Each job's DAB commit, and its tasks' digests: the commit must be on main.
    commits = {link: dab_commit(c) for link, c in configs.items()}
    digests_at = commit_digests({c for c in commits.values() if c}, ref)
    check(f"DAB commits on {ref}", next(
        ("no DAB_COMMIT recorded (run DAB with harbor/run.py)" if not c else digests_at[c]
         for c in commits.values() if not c or isinstance(digests_at[c], str)),
        "",
    ))
    expected_tasks = {
        task for d in digests_at.values() if isinstance(d, dict) for tasks in d.values() for task in tasks
    }

    check("timeout_multiplier default (None or 1.0)", next(
        (
            f"got {c.get('timeout_multiplier')}"
            for c in configs.values()
            if not _timeout_multiplier_ok(c.get("timeout_multiplier"))
            or _section_overrides(c, _MULTIPLIERS)
        ),
        "",
    ))
    check("No agent timeout overrides",
          next((_agent_override_msg(a) for a in agents.values() if a and _agent_override_msg(a)), ""))
    check("No verifier timeout overrides", next(
        (
            m
            for c in configs.values()
            for m in _section_overrides(c.get("verifier") or {}, _VERIFIER_OVERRIDES)
        ),
        "",
    ))
    check("No resource overrides", next(
        (
            m
            for c in configs.values()
            for m in _section_overrides(c.get("environment") or {}, _ENV_OVERRIDES)
        ),
        "",
    ))
    check("No extra mounts, compose files or instructions",
          next((", ".join(extra_inputs(c)) for c in configs.values() if extra_inputs(c)), ""))

    # Fetch the bulk trials once (one paginated call).
    # DAB identity is enforced trial-side (DAB task names) and via per-trial
    # task digests against each job's DAB commit.
    trials = submission_trials(submission)
    by_task = submission_by_task(trials, submission)
    short = sorted(task for task, rs in by_task.items() if len(rs) < MIN_TRIALS_PER_TASK)
    count_msg = ""
    if not expected_tasks or not by_task:
        count_msg = f"{len(by_task)} tasks; expected {len(expected_tasks)}"
    elif set(by_task) != expected_tasks:
        count_msg = (
            f"{len(by_task)} tasks; missing {len(expected_tasks - set(by_task))}, "
            f"unexpected {len(set(by_task) - expected_tasks)}"
        )
    elif short:
        count_msg = f"{short[0]} has {len(by_task[short[0]])} trials, needs at least {MIN_TRIALS_PER_TASK}"
        if len(short) > 1:
            count_msg += f" ({len(short)} tasks have too few)"
    check(f"Valid trial count ({len(expected_tasks)} tasks × ≥{MIN_TRIALS_PER_TASK})", count_msg)

    if per_trial:
        # Fetch each trial's own config + task digest -- the anti-tampering
        # the bulk data can't give: a per-trial config diverging from the
        # clean job config (e.g. a doctored timeout_multiplier), or a trial
        # that ran a changed task.
        imported, imported_msg = imported_job(jobs, configs)
        results = asyncio.run(_check_trials(trials, digests_at))
        cfg_bad, dig_bad, traj_bad, modes = ([m for m in column if m] for column in zip(*results)) \
            if results else ([], [], [], [])
        n_bad = sum(t.get("error_type") == BAD_TRIAL for t in trials)
        check("Valid per-trial records",
              f"{n_bad} {BAD_TRIAL} trial(s); only imported runs may have them" if n_bad and not imported
              else _summarize(cfg_bad, len(trials)))
        check("Valid task digests" + (" (imported run)" if imported else ""),
              imported_msg or _summarize(dig_bad, len(trials)))
        # Denominator = rewarded trials only (the ones that must be judgeable).
        check("Rewarded trials have trajectories",
              _summarize(traj_bad, sum(1 for t in trials if is_success(t.get("reward")))))
        counts = Counter(modes)
        res.prompt_mode = next(iter(counts), "")
        check("Same prompt mode in all trials",
              " + ".join(f"{m} ({n})" for m, n in counts.most_common()) if len(counts) > 1 else "")

    return res


def progress(done: int, total: int) -> str:
    return f"{done} / {total} checks done"


def render(result: Result, changed: bool = False) -> str:
    """The verdict and one row per check. The audit also fails if the trials
    `changed` after they were frozen."""
    passed = result.passed and not changed
    return "\n".join([
        f"**Result: {'PASS ✅' if passed else 'FAIL ❌'}**\n",
        f"<details{'' if passed else ' open'}><summary>Details</summary>\n",
        "| Check | Result |\n| --- | --- |",
        *(f"| {c.name} | {'✅' if c.passed else '❌ ' + escape(c.message)} |" for c in result.checks),
        "\n</details>",
    ])


def local_submission(job_dirs: list[str]) -> dict:
    """A submission for --jobs: the local job folders, counting their one
    agent and model, with no metadata (a check before submitting)."""
    keys = {
        (t.get("agent_name"), t.get("agent_version"), trial_model(t))
        for job in job_dirs for t in local_trial_rows(Path(job))
    }
    if len(keys) != 1:
        sys.exit(f"--jobs needs trials of one agent and model; found {len(keys)}: {sorted(map(str, keys))}")
    agent, version, model = keys.pop()
    configs = [job_config(job) for job in job_dirs]
    effort = next((((a.get("kwargs") or {}).get("reasoning_effort")) for c in configs
                   for a in c.get("agents", []) if a.get("name") == agent), None)
    return _LocalSubmission({
        "source_jobs": job_dirs,
        "source_filter": {"agent": agent, "agent_version": version, "model_name": model,
                          "reasoning_effort": effort},
    })


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    which = ap.add_mutually_exclusive_group(required=True)
    which.add_argument("path", type=Path, nargs="?", help="Submission JSON.")
    which.add_argument("--jobs", nargs="+", metavar="JOB_DIR",
                       help="check local job folders, with no submission JSON (a check before submitting)")
    ap.add_argument("--ref", default="origin/main",
                    help="the branch DAB commits must be on (default: origin/main)")
    ap.add_argument("--no-per-trial", action="store_true", help="Skip the slow per-trial check.")
    args = ap.parse_args()

    if args.jobs:
        missing = [j for j in args.jobs if not is_local(j)]
        if missing:
            ap.error(f"not a job folder: {', '.join(missing)}")
        submission = local_submission(args.jobs)
    else:
        submission = json.loads(args.path.read_text())

    result = run(submission, per_trial=not args.no_per_trial, ref=args.ref)
    print(f"**Static Audit**\n\n{render(result)}")
    sys.exit(0 if result.passed else 1)


if __name__ == "__main__":
    main()
