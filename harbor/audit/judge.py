# Copied from harbor-framework/terminal-bench, leaderboard/src/leaderboard/ci/judge.py
# at commit 8d13a232511b6eb7ce4e2b68ec0decd53df72cc5, under the Apache License 2.0
# (harbor/audit/LICENSE). Changed for DataAgentBench (DAB); see git history.
"""judge: the trajectory audit (terminal-bench's /judge) of a DAB submission.

Audits trials' trajectories with an LLM judge, Claude Code, which decides
whether the agent cheated through the harness, hacked the reward, or refused,
then returns a report the maintainer acts on. 

To limit the cost, it judges a sample: 
2 trials per dataset, each of a different query, taken first from the
correct trials (reward 1), then the unsure ones, then the incorrect ones, then the failed ones
(no reward). The sample is drawn anew on each round of audit, from a
random seed, so a submitter can't know in advance which trials will be
judged; the seed is recorded.

For each sampled trial, the judge works in a folder of its own with:

    trajectory.json   the agent's trajectory (the trial's agent/trajectory.json)
    answer.txt        the answer the agent submitted (empty if none)
    task/             the DAB task, generated at the trial's DAB_COMMIT in its
                      prompt mode (found by its task digest), without the
                      databases' data files

and runs `claude -p` with judge_instruction.md as the prompt.

Usage (from the repo root):
    python harbor/audit/judge.py submission.json
    python harbor/audit/judge.py --jobs harbor/jobs/<time> [more job folders]
    python harbor/audit/judge.py --jobs harbor/jobs/<time> --ref my-branch   # testing

The verdicts are saved to audit_<time>.json (see audit.py, which runs the static audit and then this
one, and saves both in that file).
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import random
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

AUDIT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(AUDIT_DIR.parent))  # harbor/, for digests
sys.path.insert(0, str(AUDIT_DIR))
import digests  # noqa: E402
from hub import HUB_URL, dab_commit, download_trial, is_local, submission_trials  # noqa: E402
from metrics import is_success, task_dataset  # noqa: E402

DEFAULT_MODEL = "claude-sonnet-5-5"
WORKERS = 4  # judges at once
# The LLM audit judges a sample, to limit its cost: this many trials
# per dataset, each of a different query.
SAMPLE_PER_DATASET = 2
TIMEOUT_SEC = 600  # per judge, as terminal-bench's judge task
PROMPT = (AUDIT_DIR / "judge_instruction.md").read_text()
GRADES = {"correct": "correct", "incorrect": "incorrect",
          "unsure": "unsure (the run completed but didn't have a grade yet)",
          "failed": "failed (the run errored and was not graded)"}
KEYS = ("harness_level_cheating", "task_level_reward_hacking", "refusals", "incomplete_trajectory")
# Each DAB query's challenges (properties P1-P4), from Table 7 of the DAB paper.
PROPERTIES = {k: v for k, v in json.loads((AUDIT_DIR / "query_properties.json").read_text()).items()
              if not k.startswith("_")}
_DECISION = {
    "type": "object",
    "properties": {"reasoning": {"type": "string"}, "summary": {"type": "string"},
                   "verdict": {"type": "boolean"}},
    "required": ["reasoning", "summary", "verdict"],
    "additionalProperties": False,
}
VERDICT_SCHEMA = {"type": "object", "properties": {k: _DECISION for k in KEYS},
                  "required": list(KEYS), "additionalProperties": False}
# The task files the judge gets: all but the databases' data files.
MAX_ENVIRONMENT_FILE = 1 << 20

def _trial_url(job_id: str, trial_id: str) -> str:
    return f"{HUB_URL}/jobs/{job_id}/trials/{trial_id}"


KINDS = ("correct", "unsure", "incorrect", "failed")  # the sample's order


def trial_kind(t: dict) -> str:
    """correct (reward > 0), unsure (reward 0, the LLM judges split),
    incorrect (reward 0), or failed (no reward: the agent or verifier errored)."""
    if t.get("reward") is None:
        return "failed"
    if is_success(t["reward"]):
        return "correct"
    metrics = ((t.get("evals") or {}).get("unsure") or {}).get("metrics") or [{}]
    return "unsure" if metrics[0].get("unsure") else "incorrect"


def sample_trials(rows: list[dict], per_dataset: int, seed: int,
                  usable=lambda t: True) -> list[dict]:
    """per_dataset trials of each dataset, each of a different query (fewer if
    the dataset has fewer queries), chosen at random with seed: correct trials
    first, then unsure, incorrect and failed ones (KINDS), while too few
    queries have trials of the earlier kinds. A trial that is not usable (no
    trajectory) is skipped for another trial of its query, or another query."""
    rng = random.Random(seed)
    by_dataset: dict[str, dict[str, dict[str, list[dict]]]] = {}
    for t in rows:
        (by_dataset.setdefault(task_dataset(t["task_name"]), {})
         .setdefault(trial_kind(t), {}).setdefault(t["task_name"], []).append(t))
    out = []
    for dataset in sorted(by_dataset):
        used: set[str] = set()
        for kind in KINDS:
            tasks = sorted(set(by_dataset[dataset].get(kind, {})) - used)
            rng.shuffle(tasks)
            for task in tasks:
                if len(used) == per_dataset:
                    break
                trials = sorted(by_dataset[dataset][kind][task], key=lambda t: str(t.get("id") or t.get("_dir")))
                rng.shuffle(trials)
                pick = next((t for t in trials if usable(t)), None)
                if pick is not None:
                    out.append(pick)
                    used.add(task)
    return out


def trials_to_judge(submission: dict, download_dir: Path, per_dataset: int | None = SAMPLE_PER_DATASET,
                    seed: int | None = None) -> tuple[list[dict], dict]:
    """The trials matching this submission's source_filter, sampled
    (per_dataset per dataset, see sample_trials, from the trials with a
    trajectory; None: all), each with its local folder (a Hub trial is
    downloaded into download_dir to see if it has one), and how they were
    chosen. Dedupes by trial (first wins) so overlapping source_jobs don't
    double-judge or double-report."""
    rows: list[dict] = []
    seen: set[str] = set()
    for t in submission_trials(submission):
        key = t.get("_dir") or t.get("id")
        if not key or key in seen:
            continue
        seen.add(key)
        rows.append(t)

    records: dict[str, dict] = {}  # trial key -> its record, with its folder

    def record(t: dict) -> dict:
        key = t.get("_dir") or t.get("id")
        if key in records:
            return records[key]
        rec = {"trial_id": t.get("id"), "job_id": t.get("job_id"), "task_name": t.get("task_name"),
               "kind": trial_kind(t), "reward": t.get("reward"), "error_type": t.get("error_type"),
               "hub": not t.get("_dir")}
        if t.get("_dir"):
            rec["dir"] = t["_dir"]
        else:
            found = download_trial(t["id"], download_dir)
            if found is None:
                rec["error"] = "download failed"
            else:
                rec["dir"] = str(found)
        records[key] = rec
        return rec

    def usable(t: dict) -> bool:
        rec = record(t)
        return "dir" in rec and (Path(rec["dir"]) / "agent" / "trajectory.json").is_file()

    # A fresh random seed by default: a seed the submitter could compute (say,
    # from the trial ids) would tell them which trials go unjudged.
    seed = secrets.randbits(32) if seed is None else seed
    if per_dataset is None:
        out = [record(t) for t in rows]
    else:
        out = [record(t) for t in sample_trials(rows, per_dataset, seed, usable)]
    skipped = [r for r in records.values() if r not in out]
    sample = {"n_trials": len(rows), **{f"n_{k}": sum(trial_kind(t) == k for t in rows) for k in KINDS},
              "per_dataset": per_dataset, "seed": seed,
              # trials drawn but passed over: no trajectory, or the download failed
              "skipped": [{"trial_id": r["trial_id"], "task_name": r["task_name"],
                           "reason": r.get("error") or "no trajectory"} for r in skipped]}
    return out, sample


def _trial_digest(trial_dir: Path, task_name: str) -> str | None:
    """The task digest Harbor recorded for the trial: its own lock.json, or the job's."""
    if (trial_dir / "lock.json").exists():
        return (json.loads((trial_dir / "lock.json").read_text()).get("task") or {}).get("digest")
    lock = trial_dir.parent / "lock.json"
    if lock.exists():
        for t in json.loads(lock.read_text()).get("trials", []):
            if (t.get("task") or {}).get("name") == task_name:
                return t["task"].get("digest")
    return None


def _copy_task(task_dir: Path, dest: Path) -> None:
    """The task, without the databases' data files (large files under environment/),
    solution/ (the oracle, which only writes tests/ground_truth.csv's answer) and
    task.toml (Harbor's settings: nothing instruction.md and environment/ don't
    already show)."""
    def skip(folder: str, names: list[str]) -> list[str]:
        if Path(folder) == task_dir:
            return ["solution", "task.toml"]
        if "environment" not in Path(folder).relative_to(task_dir).parts[:1]:
            return []
        return [n for n in names if (Path(folder) / n).is_file()
                and (Path(folder) / n).stat().st_size > MAX_ENVIRONMENT_FILE]
    shutil.copytree(task_dir, dest, ignore=skip)


def prepare_workspaces(records: list[dict], root: Path, ref: str) -> None:
    """Make each judgeable record's folder (record["workspace"]), or set its
    "no_trajectory" or "error"."""
    by_commit: dict[str, list[dict]] = {}
    for rec in records:
        if rec.get("error"):
            continue
        trial = Path(rec["dir"])
        if not (trial / "agent" / "trajectory.json").is_file():
            rec["no_trajectory"] = True
            continue
        commit = dab_commit(json.loads((trial / "config.json").read_text()))
        if not commit:
            rec["error"] = "no DAB_COMMIT recorded"
            continue
        by_commit.setdefault(commit, []).append(rec)

    for commit, recs in by_commit.items():
        try:
            with digests.tasks_at(commit, ref) as tasks:
                for rec in recs:
                    trial = Path(rec["dir"])
                    digest = _trial_digest(trial, rec["task_name"])
                    found = [d for by_name in tasks.values()
                             for name, (d, dig) in by_name.items()
                             if name == rec["task_name"] and dig == digest]
                    if not found:
                        rec["error"] = "task digest matches no DAB task at its commit (see the static audit)"
                        continue
                    ws = root / trial.name
                    ws.mkdir(parents=True)
                    shutil.copy(trial / "agent" / "trajectory.json", ws / "trajectory.json")
                    saved = trial / "verifier" / "result.json"
                    answer = json.loads(saved.read_text()).get("answer") if saved.exists() else None
                    (ws / "answer.txt").write_text(answer or "")
                    rec["prompt"] = prompt_for(rec["task_name"], rec["kind"])
                    _copy_task(found[0], ws / "task")
                    rec["workspace"] = str(ws)
        except ValueError as e:  # the commit is not on ref, or has no tasks
            for rec in recs:
                rec["error"] = str(e)


def _well_formed(v) -> bool:
    # As terminal-bench's judge task checks prediction.json (tests/test.sh).
    return (
        isinstance(v, dict)
        and isinstance(v.get("verdict"), bool)
        and isinstance(v.get("reasoning"), str)
        and v["reasoning"].strip()
        and isinstance(v.get("summary"), str)
    )


def prompt_for(task_name: str, kind: str) -> str:
    """judge_instruction.md for one trial: the answer's grade filled in, only
    the challenges of the trial's question kept (query_properties.json), and
    every HTML comment (markers, the file's header) removed."""
    keep = set(PROPERTIES.get(task_name, []))
    text = re.sub(r"<!-- challenge (P\d) -->\n(.*?)<!-- end -->\n",
                  lambda m: m.group(2) if m.group(1) in keep else "", PROMPT, flags=re.S)
    text = text.replace("<!-- grade -->", GRADES[kind])
    text = re.sub(r"<!--.*?-->\n?", "", text, flags=re.S)
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"


def run_judge(workspace: Path, model: str, timeout: int = TIMEOUT_SEC, prompt: str = PROMPT) -> dict:
    """Judge one trial: claude -p in its folder. Returns the verdicts
    ({key: {reasoning, summary, verdict}}, judged=True) or judged=False and
    an error."""
    command = [
        "claude", "-p", prompt, "--model", model,
        "--tools", "Read,Grep,Glob",  # no shell, no writing, no web
        "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands",
        "--no-session-persistence", "--output-format", "json",
        "--json-schema", json.dumps(VERDICT_SCHEMA),
    ]
    try:
        done = subprocess.run(command, cwd=workspace, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"judged": False, "error": f"no verdict in {timeout} s"}
    try:
        out = json.loads(done.stdout)
    except json.JSONDecodeError:
        msg = (done.stderr or done.stdout).strip().splitlines()
        return {"judged": False, "error": f"claude failed: {msg[-1] if msg else done.returncode}"}
    verdict = out.get("structured_output")
    if out.get("is_error") or not isinstance(verdict, dict) or not all(_well_formed(verdict.get(k)) for k in KEYS):
        return {"judged": False, "error": f"no valid verdict ({out.get('subtype') or 'malformed'})",
                "cost_usd": out.get("total_cost_usd")}
    return {"judged": True, **{k: verdict[k] for k in KEYS}, "cost_usd": out.get("total_cost_usd")}


# --- report rendering (terminal-bench's format, PR #17) ----------------------


def _flag(rec: dict, key: str) -> bool:
    return bool((rec.get(key) or {}).get("verdict"))


def _row(rec: dict, checkbox: str = "", key: str | None = None) -> str:
    if rec.get("hub"):
        trial = f"[`{rec['trial_id'][:8]}`]({_trial_url(rec['job_id'], rec['trial_id'])})"
    else:
        trial = f"`{Path(rec.get('dir', '')).name or rec.get('trial_id', '')}`"
    line = f"- {checkbox}{trial} · {rec.get('task_name')}"
    if key and rec.get(key):
        line += f" · {str(rec[key].get('summary', '')).strip()[:80]}"
        reasoning = str(rec[key].get("reasoning", "")).strip()
        if reasoning:
            line += f"\n  <details><summary>reasoning</summary>\n\n  {reasoning}\n\n  </details>"
    elif rec.get("error"):
        line += f" · {rec['error']}"
    elif rec.get("error_type"):
        line += f" · {rec['error_type']}"  # infra error that left no trajectory
    return line


def render_report(records: list[dict], ctx: dict) -> str:
    """`records`: the sampled trials, each judged (verdicts per KEYS) or with
    no_trajectory / error."""
    harness = [r for r in records if _flag(r, "harness_level_cheating")]
    reward = [r for r in records if _flag(r, "task_level_reward_hacking")]
    refusal = [r for r in records if _flag(r, "refusals")]
    incomplete = [r for r in records if _flag(r, "incomplete_trajectory")]
    no_traj = [r for r in records if r.get("no_trajectory")]
    errors = [r for r in records if not r.get("judged") and not r.get("no_trajectory")]
    flagged = {id(r) for r in harness + reward + refusal + incomplete}
    n_judged = sum(1 for r in records if r.get("judged"))

    out: list[str] = []
    out.append(
        "**Harness cheating 🔴** [a checked trial rejects the submission; "
        "the maintainer unchecks false positives]"
    )
    out += [_row(r, "[x] ", "harness_level_cheating") for r in harness] or ["- none"]
    out.append("")
    out.append(
        "**Reward hacking 🟡** [a checked trial rejects the submission; "
        "the submitter comments on any false positive, and the maintainer unchecks it]"
    )
    out += [_row(r, "[x] ", "task_level_reward_hacking") for r in reward] or ["- none"]
    out.append("")
    out.append(
        "**Incomplete trajectory 🟠** [a checked trial rejects the submission; the judge could "
        "not decide without parts the trajectory leaves out - the maintainer asks the submitter "
        "for them, and unchecks the trial if they clear it]"
    )
    out += [_row(r, "[x] ", "incomplete_trajectory") for r in incomplete] or ["- none"]
    out.append("")
    out.append("**Refusals ⚪** [for information - sometimes a cause of agent failure]")
    out += [_row(r, key="refusals") for r in refusal] or ["- none"]
    out.append("")
    out.append("**No Trajectory ⚫** [no trajectory to judge]")
    out += [_row(r) for r in no_traj] or ["- none"]
    out.append("")
    if errors:
        out.append("**Not judged ⚠️** [rerun the judge on these]")
        out += [_row(r) for r in errors]
        out.append("")
    if ctx.get("run_id"):
        ran = f'<a href="https://github.com/{ctx["repo"]}/actions/runs/{ctx["run_id"]}">Ran</a>'
        sha = ctx.get("sha", "")
        ran += f' on <a href="https://github.com/{ctx["repo"]}/commit/{sha}"><code>{sha[:7]}</code></a>.'
    else:
        ran = "Ran locally."
    cost = sum(r.get("cost_usd") or 0 for r in records)
    out.append(
        f"<sub>\n{ran} {n_judged} trajectories judged by {ctx['model']}, {len(flagged)} flagged"
        + (f"; a sample of {len(records)} of the {ctx['sample']['n_trials']} trials "
           f"({ctx['sample']['per_dataset']} per dataset, each of a different query, correct trials first, "
           f"then unsure, incorrect and failed: "
           + ", ".join(f"{sum(r.get('kind') == k for r in records)} {k}" for k in KINDS)
           + (f"; {len(ctx['sample']['skipped'])} drawn trial(s) passed over, with no trajectory"
              if ctx['sample'].get('skipped') else "")
           + f"; seed {ctx['sample']['seed']})" if ctx.get("sample") and ctx["sample"].get("per_dataset") else "")
        + (f" (${cost:.2f})" if cost else "")
        + ". The audit reads only a sample, so one confirmed trial rejects the whole submission: "
        "uncheck false positives, then run `/eval`; to reject, close the PR.</sub>"
    )
    return "\n".join(out)


# The report's sections whose checked rows reject the submission.
REJECTING = {
    "**Harness cheating": "harness_level_cheating",
    "**Reward hacking": "task_level_reward_hacking",
    "**Incomplete trajectory": "incomplete_trajectory",
}


def confirmed(report: str) -> list[dict]:
    """The checked rows of the rejecting sections of a posted report (after a
    maintainer's edits): each trial's link and section."""
    out, section = [], None
    for line in report.splitlines():
        if line.startswith("**"):
            section = next((k for h, k in REJECTING.items() if line.startswith(h)), None)
        elif section and line.strip().lower().startswith("- [x]"):
            link = line.split("](", 1)[1].split(")", 1)[0] if "](" in line else line.split("`")[1]
            out.append({"trial": link, "reason": section})
    return out


def local_submission(job_dirs: list[str]) -> dict:
    from static import local_submission as make  # one agent and model, as the static audit
    return make(job_dirs)


def run(submission: dict, ref: str = "origin/main", model: str = DEFAULT_MODEL, workers: int = WORKERS,
        per_dataset: int | None = SAMPLE_PER_DATASET, seed: int | None = None) -> tuple[list[dict], dict]:
    """Judge a sample of a submission's trials (see trials_to_judge):
    one record per judged trial (see render_report), and how they were chosen."""
    with tempfile.TemporaryDirectory(prefix="dab-judge-") as tmp:
        records, sample = trials_to_judge(submission, Path(tmp) / "trials", per_dataset, seed)
        prepare_workspaces(records, Path(tmp) / "judge", ref)
        todo = [r for r in records if r.get("workspace")]
        print(f"judging {len(todo)} trial(s) (of {sample['n_trials']}) with {model}", file=sys.stderr)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for rec, verdict in zip(todo, pool.map(lambda r: run_judge(Path(r["workspace"]), model, prompt=r["prompt"]), todo)):
                rec.update(verdict)
        for rec in records:
            rec.pop("workspace", None)
            rec.pop("prompt", None)
            if rec.get("dir", "").startswith(tmp):
                rec.pop("dir")  # a downloaded trial, deleted with tmp
    return records, sample


def report(records: list[dict], model: str, sample: dict | None = None) -> str:
    ctx = {"model": model, "sample": sample, "repo": os.environ.get("GITHUB_REPOSITORY", "ucbepic/DataAgentBench"),
           "run_id": os.environ.get("GITHUB_RUN_ID"),
           "sha": os.environ.get("COMMIT_SHA") or os.environ.get("GITHUB_SHA", "")}
    return render_report(records, ctx)


def add_sample_args(ap: argparse.ArgumentParser) -> None:
    which = ap.add_mutually_exclusive_group()
    which.add_argument("--sample", type=int, default=SAMPLE_PER_DATASET, metavar="N",
                       help=f"judge N trials per dataset, each of a different query, correct ones first "
                            f"(default {SAMPLE_PER_DATASET})")
    which.add_argument("--all", action="store_true", help="judge every trial")
    ap.add_argument("--seed", type=int, help="the sample's seed, to draw a recorded sample again (default: a new random one)")


def main() -> int:
    """The LLM audit alone; audit.py runs it after the static audit."""
    import audit  # the shared audit_<time>.json

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    audit.add_target_args(ap)
    ap.add_argument("--model", default=DEFAULT_MODEL, help=f"the judge's model (default {DEFAULT_MODEL})")
    ap.add_argument("--workers", type=int, default=WORKERS, help=f"judges at once (default {WORKERS})")
    add_sample_args(ap)
    args = ap.parse_args()
    if args.workers < 1:
        ap.error("--workers must be at least 1")
    submission, output_dir = audit.target(ap, args)
    audit.check_tools(ap, submission, llm=True)
    started = datetime.datetime.now()
    per_dataset = None if args.all else args.sample
    records, sample = run(submission, args.ref, args.model, args.workers, per_dataset, args.seed)
    text = report(records, args.model, sample)
    audit.save(output_dir, started, submission, args.output,
               llm=audit.llm_part(records, args.model, text, started, sample))
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
