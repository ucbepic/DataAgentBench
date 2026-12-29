# Copied from harbor-framework/terminal-bench, leaderboard/src/leaderboard/ci/static_analysis.py
# at commit 8d13a232511b6eb7ce4e2b68ec0decd53df72cc5, under the Apache License 2.0
# (harbor/audit/LICENSE). Changed for DataAgentBench (DAB); see git history.
"""static: run the static checks on a DAB submission and render the report
(a PR comment, in Markdown).

Checks the job configs (timeouts, overrides, extra inputs), the trial count,
and each trial's own config, task digest and trajectory; computes pass@1 and
the error breakdown; and renders one row per check. 

A trial's task digest
must equal its task's digest at the DAB commit its job ran from (DAB_COMMIT,
recorded by harbor/run.py), as harbor/digests.py computes it; that commit must
be on DAB's main branch and not older than the task's entry in
min_commits.json. Job and trial access lives in hub.py; metrics in metrics.py.

imported_jobs.json lists the DAB team's six baselines that ran before DAB had
Harbor tasks. The report labels them "Imported run", and only they may have
BadTrial trials (scored 0); any other submission with bad trials is rejected.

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
import os
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

AUDIT_DIR = Path(__file__).resolve().parent
REPO_ROOT = AUDIT_DIR.parent.parent
sys.path.insert(0, str(AUDIT_DIR.parent))  # harbor/: digests.py
sys.path.append(str(REPO_ROOT))  # eval/: the default judge ensemble

import digests  # noqa: E402
from eval.eval import ENSEMBLE, parse_ensemble  # noqa: E402
from hub import (  # noqa: E402
    dab_commit,
    is_local,
    job_config,
    job_id,
    local_trial_detail,
    local_trial_rows,
    submission_trials,
    trial_model,
)
from metrics import (  # noqa: E402
    RESOURCE_HEADERS,
    compute_metrics,
    compute_resource_metrics,
    format_resource_cells,
    is_success,
    submission_by_task,
    write_submission_results,
)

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
    pass_at_1: float = 0.0
    per_dataset: dict = field(default_factory=dict)
    prompt_mode: str = ""
    n_default_judge: int = 0  # trials judged by the default ensemble (the rest are re-judged)
    resources: dict = field(default_factory=dict)
    n_trials: int = 0
    errors: Counter = field(default_factory=Counter)
    imported: dict | None = None  # the job's entry in imported_jobs.json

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


def _trial_msgs(
    payload: dict, digests_at: dict[str, dict | str]
) -> tuple[str, str, str, str, bool]:
    """(config, task-digest, trajectory) failure msgs for one trial ('' =
    clean), the prompt mode its digest matched, and whether it used the
    default judge ensemble.

    digests_at maps each DAB commit of the submission to its tasks' digests
    ({prompt mode: {task: digest}}, from harbor/digests.py), or to the reason
    it has none (not on main). Trajectory is required only for rewarded
    trials -- /audit can only score those, and a pass with no ATIF trajectory
    can't be audited for reward hacking. Failed/errored trials often
    legitimately have none.
    """
    config = payload.get("config")
    if not isinstance(config, dict):
        return "missing config", "missing config", "missing config", "", False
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
    return cfg_msg, dig_msg, traj_msg, mode, uses_default_judge(config)


async def _check_trials(
    trials: list[dict], digests_at: dict[str, dict | str],
) -> list[tuple[str, str, str, str, bool]]:
    """Fetch each trial detail (from the Hub, concurrently, or from its local
    folder) and return _trial_msgs per trial."""
    sem = asyncio.Semaphore(TRIAL_CONCURRENCY)
    client = None
    if any("_dir" not in t for t in trials):
        from harbor.hub.client import HubClient

        client = HubClient()

    async def one(trial: dict) -> tuple[str, str, str, str, bool]:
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
                return msg, msg, "", "", False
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


def run(
    submission: dict,
    *,
    per_trial: bool = True,
    ref: str = "origin/main",
    allow_local: bool = False,
) -> Result:
    res = Result()
    sf = submission["source_filter"]
    md = submission.get("metadata")
    jobs = submission.get("source_jobs")
    allow = allow_local or isinstance(submission, _LocalSubmission)
    if not isinstance(jobs, list) or not jobs:
        jobs_msg = "source_jobs is empty"
    elif any(not isinstance(link, str) or not link.strip() for link in jobs):
        jobs_msg = "source_jobs must contain non-empty job links"
    elif not allow and (local := [link for link in jobs if is_local(link)]):
        jobs_msg = f"local path(s) not allowed in submission: {', '.join(local)}"
    else:
        jobs_msg = ""
    res.checks.append(Check("Valid source_jobs", not jobs_msg, jobs_msg))
    if jobs_msg:
        return res

    configs = {link: job_config(link) for link in jobs}
    agents = {link: matching_agent(c, sf) for link, c in configs.items()}

    ok = bool(agents) and all(agents.values())
    res.checks.append(
        Check("Valid source_filter", ok, "" if ok else "no matching agent in job config")
    )

    if md is not None:  # --jobs (a check before submitting) has no metadata
        missing_md = [f for f in REQUIRED_METADATA if not md.get(f)]
        res.checks.append(
            Check("Valid metadata", not missing_md, "missing " + ", ".join(missing_md))
        )

    res.imported, imported_msg = imported_job(jobs, configs)
    if imported_msg:
        res.checks.append(Check("Valid imported run", False, imported_msg))

    # Each job's DAB commit, and its tasks' digests: the commit must be on main.
    commits = {link: dab_commit(c) for link, c in configs.items()}
    digests_at = commit_digests({c for c in commits.values() if c}, ref)
    bad_commit = next(
        (f"no DAB_COMMIT recorded (run DAB with harbor/run.py)" if not c else digests_at[c]
         for c in commits.values() if not c or isinstance(digests_at[c], str)),
        "",
    )
    res.checks.append(Check(f"DAB commits on {ref}", not bad_commit, bad_commit))
    expected_tasks = {
        task for d in digests_at.values() if isinstance(d, dict) for tasks in d.values() for task in tasks
    }

    tm_bad = next(
        (
            f"got {c.get('timeout_multiplier')}"
            for c in configs.values()
            if not _timeout_multiplier_ok(c.get("timeout_multiplier"))
            or _section_overrides(c, _MULTIPLIERS)
        ),
        "",
    )
    res.checks.append(Check("timeout_multiplier default (None or 1.0)", not tm_bad, tm_bad))

    ag_bad = next((_agent_override_msg(a) for a in agents.values() if a and _agent_override_msg(a)), "")
    res.checks.append(Check("No agent timeout overrides", not ag_bad, ag_bad))

    v_bad = next(
        (
            m
            for c in configs.values()
            for m in _section_overrides(c.get("verifier") or {}, _VERIFIER_OVERRIDES)
        ),
        "",
    )
    res.checks.append(Check("No verifier timeout overrides", not v_bad, v_bad))

    r_bad = next(
        (
            m
            for c in configs.values()
            for m in _section_overrides(c.get("environment") or {}, _ENV_OVERRIDES)
        ),
        "",
    )
    res.checks.append(Check("No resource overrides", not r_bad, r_bad))

    x_bad = next((", ".join(extra_inputs(c)) for c in configs.values() if extra_inputs(c)), "")
    res.checks.append(Check("No extra mounts, compose files or instructions", not x_bad, x_bad))

    # Fetch the bulk trials once; metrics/errors/counts derive from it (one
    # paginated call).
    # DAB identity is enforced trial-side (DAB task names) and via per-trial
    # task digests against each job's DAB commit.
    trials = submission_trials(submission)
    by_task = submission_by_task(trials, submission)
    for t in trials:
        if t.get("error_type") is not None:
            res.errors[t["error_type"]] += 1
    if res.errors[BAD_TRIAL] and not res.imported:
        res.checks.append(Check("No BadTrial trials", False,
                                f"{res.errors[BAD_TRIAL]} trial(s); only imported runs may have them"))

    count_msg = ""
    if not expected_tasks or not by_task:
        count_msg = f"{len(by_task)} tasks; expected {len(expected_tasks)}"
    elif set(by_task) != expected_tasks:
        count_msg = (
            f"{len(by_task)} tasks; missing {len(expected_tasks - set(by_task))}, "
            f"unexpected {len(set(by_task) - expected_tasks)}"
        )
    elif any(len(rs) < MIN_TRIALS_PER_TASK for rs in by_task.values()):
        short = sum(len(rs) < MIN_TRIALS_PER_TASK for rs in by_task.values())
        count_msg = f"{short} task(s) below {MIN_TRIALS_PER_TASK} trials"
    res.checks.append(
        Check(f"Valid trial count ({len(expected_tasks)} tasks × ≥{MIN_TRIALS_PER_TASK})", not count_msg, count_msg)
    )
    res.n_trials = sum(len(rs) for rs in by_task.values())
    res.pass_at_1, res.per_dataset = compute_metrics(by_task)
    res.resources = compute_resource_metrics(trials)

    if per_trial:
        # Fetch each trial's own config + task digest -- the anti-tampering
        # the bulk data can't give: a per-trial config diverging from the
        # clean job config (e.g. a doctored timeout_multiplier), or a trial
        # that ran a changed task.
        results = asyncio.run(_check_trials(trials, digests_at))
        cfg_bad = [m for m, _, _, _, _ in results if m]
        dig_bad = [m for _, m, _, _, _ in results if m]
        traj_bad = [m for _, _, m, _, _ in results if m]
        res.checks.append(
            Check("Valid per-trial records", not cfg_bad, _summarize(cfg_bad, len(trials)))
        )
        res.checks.append(
            Check("Imported run (see the note)" if res.imported else "Valid task digests",
                  not dig_bad, _summarize(dig_bad, len(trials)))
        )
        # Denominator = rewarded trials only (the ones that must be judgeable).
        n_rewarded = sum(1 for t in trials if is_success(t.get("reward")))
        res.checks.append(
            Check(
                "Rewarded trials have trajectories",
                not traj_bad,
                _summarize(traj_bad, n_rewarded),
            )
        )
        modes = Counter(mode for _, _, _, mode, _ in results if mode)
        res.prompt_mode = " + ".join(f"{m} ({n})" for m, n in modes.most_common()) if len(modes) > 1 \
            else next(iter(modes), "")
        res.checks.append(
            Check("Same prompt mode in all trials", len(modes) <= 1, res.prompt_mode if len(modes) > 1 else "")
        )
        res.n_default_judge = sum(1 for *_, default in results if default)

    return res


def _footer_ran(ctx: dict) -> str:
    repo, run_id, sha = ctx["repo"], ctx["run_id"], ctx["sha"]
    if run_id == "0":  # not in a GitHub workflow
        return "Ran locally."
    run = f'<a href="https://github.com/{repo}/actions/runs/{run_id}">Ran</a>'
    commit = f'<a href="https://github.com/{repo}/commit/{sha}"><code>{sha[:7]}</code></a>'
    return f"{run} on {commit}."


def context() -> dict:
    """Where the audit runs, for the report's footer."""
    return {
        "repo": os.environ.get("GITHUB_REPOSITORY", "ucbepic/DataAgentBench"),
        "run_id": os.environ.get("GITHUB_RUN_ID", "0"),
        # COMMIT_SHA lets CI pass the PR head sha (GITHUB_SHA is the base on
        # pull_request_target).
        "sha": os.environ.get("COMMIT_SHA") or os.environ.get("GITHUB_SHA", "0000000"),
    }


def _imported_note(result: Result) -> str:
    job = result.imported
    older = "; ".join(f"{part}: {queries}" for part, queries in job["older_text"].items())
    return (
        f"**Imported run.** {job['run']}, one of the DAB team's six baselines in "
        f"`harbor/audit/imported_jobs.json`. It ran from {job['ran']}, before DAB had Harbor tasks, so Harbor "
        "did not run it. Its task digests name the v2.0 tasks that its answers are scored against, not the "
        f"tasks that it ran. Queries that had older text in the run ({older}) are scored as usual. "
        f"{result.errors[BAD_TRIAL]} bad trial(s) are scored 0 by hand (`{BAD_TRIAL}`). "
        "Any other submission with bad trials is rejected instead.\n"
    )


def render(result: Result, submission: dict, ctx: dict) -> str:
    sf = submission["source_filter"]
    md = submission.get("metadata") or {}
    failing = [c for c in result.checks if not c.passed]
    passing = [c for c in result.checks if c.passed]
    out: list[str] = []

    if result.passed:
        out.append("✅ **Static Audit** [PASS]\n")
    else:
        out.append(f"❌ **Static Audit** [{len(failing)} checks failed]\n")
        out.append("| Check | Result |\n| --- | --- |")
        out += [f"| {c.name} | {c.message} |" for c in failing]
        out.append("")

    out.append(f"<details><summary>{len(passing)} checks passed</summary>\n")
    out.append("| Check | Result |\n| --- | :---: |")
    out += [f"| {c.name} | ✅ |" for c in passing]
    out.append("\n</details>\n")

    if result.imported:
        out.append(_imported_note(result))

    ran = _footer_ran(ctx)
    if result.passed:
        out.append("**Trial Summary**\n")
        out.append("| Result | Count |\n| --- | --- |")
        out.append(f"| No error | {result.n_trials - sum(result.errors.values())} |")
        out += [f"| {et} | {n} |" for et, n in result.errors.most_common()]
        out.append(f"| **Total** | **{result.n_trials}** |\n")

        effort = sf.get("reasoning_effort")
        resources = " | ".join(format_resource_cells(result.resources))
        model = sf.get("model_name")
        agent = md.get("agent") or sf.get("agent")
        team = f"[{md['team']}]({md['team_url']})" if md.get("team_url") else (md.get("team") or "—")
        out.append("**Submission Summary**")
        out.append(
            "| Model | Effort | Agent [team] | Date | Prompt mode | pass@1 | "
            + " | ".join(RESOURCE_HEADERS)
            + " |\n|" + " --- |" * (6 + len(RESOURCE_HEADERS))
        )
        out.append(
            f"| {model} | {effort} "
            f"| {agent} [{team}] | "
            f"{md.get('date')} | {result.prompt_mode} | {100 * result.pass_at_1:.1f}% "
            f"| {resources} |\n"
        )
        out.append(f"<details><summary>pass@1 per dataset</summary>\n")
        out.append("| Dataset | pass@1 |\n| --- | ---: |")
        out += [f"| {d} | {100 * v:.1f}% |" for d, v in result.per_dataset.items()]
        out.append("\n</details>\n")
        rejudge = result.n_trials - result.n_default_judge
        out.append(
            f"<sub>{ran} pass@1 averages the datasets; errored trials count `reward 0`. "
            f"{result.n_default_judge} trial(s) were judged by the default judge ensemble"
            + (f"; the other {rejudge} will be re-judged with it." if rejudge else ".")
            + "</sub>"
        )
    else:
        out.append("**This is not a valid submission.**\n")
        out.append(f"<sub>{ran}</sub>")

    return "\n".join(out)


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
    ap.add_argument(
        "--write-metrics",
        action="store_true",
        help="Recompute the derived results (metrics with /eval's rewards, "
        "plus the materialized trial ids when present), write them into the "
        "submission JSON in place, print the metrics, and exit -- used by "
        "/apply.",
    )
    args = ap.parse_args()

    if args.jobs:
        missing = [j for j in args.jobs if not is_local(j)]
        if missing:
            ap.error(f"not a job folder: {', '.join(missing)}")
        submission = local_submission(args.jobs)
    else:
        submission = json.loads(args.path.read_text())
    if args.write_metrics:
        if args.path is None:
            ap.error("--write-metrics needs a submission JSON")
        write_submission_results(submission)
        args.path.write_text(json.dumps(submission, indent=2) + "\n")
        print(json.dumps(submission["metrics"]))
        return

    result = run(submission, per_trial=not args.no_per_trial, ref=args.ref, allow_local=bool(args.jobs))
    print(render(result, submission, context()))
    sys.exit(0 if result.passed else 1)


if __name__ == "__main__":
    main()
