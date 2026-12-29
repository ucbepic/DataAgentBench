"""review: the leaderboard review commands (/check, /audit, /eval, /apply) of a
submission PR. The only script the leaderboard workflows run.

    python .github/scripts/review.py start <step> <pr>     # may the step run? then a first report
    python .github/scripts/review.py <step> <pr>           # run the step, with progress in its report
    python .github/scripts/review.py stopped <step> <pr>   # after a failed or cancelled job

Each step has one report on the PR (pr.Report), which it edits as it runs;
/apply posts it only at the end.
`start` needs only `gh` and Python's standard library, so that the PR shows the
command's answer before Harbor is installed. The exit status is 1 if the step
could not run or finish; a review that finished and says FAIL exits 0.

The scripts are main's own. From the PR they read one JSON file, as data.

Environment: GH_TOKEN; COMMENT, the comment that started /audit (its options);
HARBOR_API_KEY for every step; and the keys of harbor/audit/judge.py and
eval/eval.py for /audit and /eval.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO_ROOT / ".github" / "scripts"), str(REPO_ROOT / "harbor" / "audit")]
import apply  # noqa: E402
import audit  # noqa: E402
import evaluate  # noqa: E402
import judge  # noqa: E402
import static  # noqa: E402
from freeze import fingerprint  # noqa: E402
from metrics import write_submission_results  # noqa: E402
from pr import STEPS, Refused, Report, gh, git, repo, require, submission  # noqa: E402
from text import escape  # noqa: E402

TITLES = {"check": "Static Audit", "audit": "Agentic Audit", "eval": "Answer Evaluation",
          "apply": "Applying the submission"}
STARTING = {"check": f"0 / {static.N_CHECKS} checks done", "audit": "Starting",
            "eval": "Starting"}  # /apply shows no progress
AUDIT_OPTIONS = re.compile(r"/audit(\s+(--all|--sample\s+[0-9]{1,9}|--seed\s+[0-9]{1,10}))*\s*")
CHANGED = "The submission changed after it was frozen. Please open a new PR."


# --- the reports, from plain data ---------------------------------------------


def _layout(step: str, progress: str, result: str = "") -> str:
    """A report: the step's name, how far it is, and at the end its result."""
    return "\n\n".join(part for part in (f"**{TITLES[step]}**", progress, result) if part)


def progress_report(step: str, progress: str) -> str:
    return _layout(step, f"⏳ {progress}")


def stopped_report(step: str, progress: str, reason: str, run_url: str) -> str:
    """`progress`: how far the step was."""
    return _layout(step, progress, f"**Result: STOPPED ⚠️**\n\n{reason}\n\nSee the [log]({run_url}) of the run.")


def check_report(result: static.Result, changed: bool = False, done: int | None = None) -> str:
    """`changed`: an earlier /check froze the submission, and it is not the
    same any more. `done`: the number of checks, if not the result's."""
    if changed:
        ending = CHANGED
    elif result.passed:
        ending = "Submission frozen: you are not allowed to change the submission in this PR. Next: `/audit`"
    else:
        ending = "Please fix the submission in this PR. A benchmark maintainer will check it again after the fix."
    return _layout("check", static.progress(len(result.checks) if done is None else done, static.N_CHECKS),
                   f"{static.render(result, changed)}\n\n{ending}")


def audit_report(records: list[dict], run_url: str) -> str:
    ending = {"pass": "Next: `/eval`", "fail": "Submission rejected.",
              "stopped": "Comment `/audit` to run it again."}[judge.outcome(records)]
    return _layout("audit", judge.progress(*judge.count(records)), f"{judge.render(records, run_url)}\n\n{ending}")


def eval_report(records: list[dict], spot: dict) -> str:
    phrase = evaluate.spot_phrase(spot)
    return _layout("eval", evaluate.judge_progress(len(records), len(records)),
                   f"{evaluate.render(records)}\n\nNext: `/apply`" + (f"\n\n<sub>{phrase}</sub>" if phrase else ""))


def apply_report(accepted: dict) -> str:
    return apply.render(accepted)


# --- the steps ------------------------------------------------------------------


def run_url() -> str:
    return f"{os.environ['GITHUB_SERVER_URL']}/{repo()}/actions/runs/{os.environ['GITHUB_RUN_ID']}"


def results_dir() -> Path:
    """Where the workflow finds the result file to upload."""
    return Path(os.environ["RUNNER_TEMP"])


def audit_options() -> tuple[int | None, int | None]:
    """/audit's options, from the comment that started it: the number of trials
    per dataset (None for all), and the seed (None for a new one)."""
    line = os.environ["COMMENT"].split("\n")[0]
    if not AUDIT_OPTIONS.fullmatch(line):
        raise Refused("The options are `--sample N`, `--all` and `--seed N`.")
    given = dict(re.findall(r"--(\w+)\s*([0-9]*)", line))
    return (None if "all" in given else int(given.get("sample", judge.SAMPLE_PER_DATASET)),
            int(given["seed"]) if "seed" in given else None)


def load(step: str, pr: str) -> tuple[dict, str, dict, dict[str, Report]]:
    """The PR, its file's path, the submission, and the reports of the earlier
    steps. Raises Refused if the step may not run."""
    if step == "audit":
        audit_options()
    pull, path, sub = submission(pr)
    if step == "apply" and pull["state"] != "open" and not pull["merged"]:
        raise Refused("The pull request is closed.")
    return pull, path, sub, require(pr, step, pull["head"]["sha"])


def show(report: Report, progress: str) -> None:
    report.progress(progress_report(report.step, progress), progress=progress)


def same_trials(sub: dict, reports: dict[str, Report]) -> None:
    if fingerprint(sub) != reports["check"].state["frozen"]:
        raise Refused(CHANGED)


def run_check(pr: str, report: Report) -> None:
    pull, _, sub, _ = load("check", pr)
    # Read before the checks: if the trials change during the checks, they no
    # longer match what is frozen.
    now = None if static.source_jobs_error(sub) else fingerprint(sub)
    result = static.run(sub, on_check=lambda done, total: show(report, static.progress(done, total)))
    frozen = report.state.get("frozen")
    changed = bool(frozen and now and now != frozen)
    passed = result.passed and not changed
    facts = {"frozen": now, "mode": result.prompt_mode, "head": pull["head"]["sha"]} if passed else {}
    report.write("pass" if passed else "fail", check_report(result, changed), **facts)


def run_audit(pr: str, report: Report) -> None:
    started = datetime.datetime.now()
    _, _, sub, reports = load("audit", pr)
    same_trials(sub, reports)
    per_dataset, seed = audit_options()
    records, sample = judge.run(sub, per_dataset=per_dataset, seed=seed,
                                on_judged=lambda done, total: show(report, judge.progress(done, total)))
    text = audit_report(records, run_url())
    audit.save(results_dir(), started, sub, results_dir() / "audit.json",
               llm=audit.llm_part(records, judge.DEFAULT_MODEL, text, started, sample))
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as page:
        page.write(judge.render_reasons(records, judge.DEFAULT_MODEL, sample) + "\n")
    outcome = judge.outcome(records)
    report.write(outcome, text)
    if outcome == "fail":
        gh(f"repos/{repo()}/pulls/{pr}", "PATCH", state="closed")


def run_eval(pr: str, report: Report) -> None:
    started = datetime.datetime.now()
    _, _, sub, reports = load("eval", pr)
    same_trials(sub, reports)
    with tempfile.TemporaryDirectory() as tmp:
        records, spot = evaluate.run(sub, Path(tmp), rejudge_all=bool(report.state.get("spot_failed")),
                                     progress=lambda text: show(report, text))
    # A failed spot check stays in the report from here on, even if the step stops.
    report.state["spot_failed"] = evaluate.spot_failed(spot)
    text = eval_report(records, spot)
    evaluate.save(results_dir() / "eval.json", started, records, spot, text)
    report.write("pass", text)


def run_apply(pr: str, report: Report) -> None:
    pull, path, sub, reports = load("apply", pr)
    commit = apply.published(pr, pull["head"]["sha"])
    if commit is None:
        same_trials(sub, reports)
        evaluation = read_evaluation(reports["eval"])
        listed, correct = evaluate.checked(reports["eval"].body)
        if listed != {t["trial_id"] for t in evaluation["trials"] if t["verdict"] == "unsure"}:
            raise Refused("The `/eval` report does not list the unsure answers of its results. "
                          "Comment `/eval` to run it again.")
        check = reports["check"]
        apply.add_results(sub, evaluation, correct, check.state["frozen"], {s: r.url for s, r in reports.items()})
        write_submission_results(sub)
        mode = check.state["mode"]
        row = apply.website_row(sub, evaluation, mode, pull)
        commit = apply.publish(pull, path, sub, row, mode, f"{datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d}")
    # A push made with the workflow's token starts no other workflow.
    gh(f"repos/{repo()}/actions/workflows/deploy-docs-pages.yml/dispatches", "POST", ref="main")
    report.write("pass", apply_report(json.loads(git("show", f"{commit}:{path}"))))
    try:
        apply.delete_branch(pull)
    except Exception as e:  # noqa: BLE001 -- the submission is published; only the branch is left
        print(f"::warning::could not delete the PR's branch ({type(e).__name__})")
        traceback.print_exc()


def read_evaluation(report: Report) -> dict:
    """The results that the /eval run of this report saved."""
    with tempfile.TemporaryDirectory() as tmp:
        done = subprocess.run(["gh", "run", "download", report.state["run"], "-R", repo(), "-n", "dab-eval", "-D", tmp],
                              capture_output=True, text=True)
        if done.returncode != 0:
            print(done.stderr, file=sys.stderr)
            raise Refused("The results of `/eval` are not on GitHub any more. Comment `/eval` to run it again.")
        return json.loads((Path(tmp) / "eval.json").read_text())


# --- the command line -------------------------------------------------------------


def reason(step: str, error: BaseException) -> str:
    """Why a step stopped, for its report, and what to do."""
    if isinstance(error, Refused):
        return str(error)
    # The modules of harbor/audit/ stop with sys.exit(message). Any other
    # error's text stays in the run's log, where GitHub hides the secrets.
    why = escape(error.code) if isinstance(error, SystemExit) and isinstance(error.code, str) \
        else f"Unexpected error: `{type(error).__name__}`."
    return f"{why}\n\nComment `/{step}` to run it again."


def start(step: str, pr: str) -> int:
    """Show the step as running, or say why it may not run. A refusal does not
    touch the step's earlier report, except that a bad file fails /check."""
    try:
        load(step, pr)
    except (Exception, SystemExit) as e:  # noqa: BLE001 -- the person who commented gets the reason
        traceback.print_exc()
        if step == "check" and isinstance(e, Refused):
            report = Report.load(pr, step)
            result = static.Result([static.Check("Valid submission file", False, str(e))])
            report.write("fail", check_report(result, done=0))
        else:
            gh(f"repos/{repo()}/issues/{pr}/comments", "POST", body=f"❌ `/{step}`: {reason(step, e)}")
        return 1
    if progress := STARTING.get(step):
        Report.load(pr, step).write("running", progress_report(step, progress), progress=progress)
    return 0


def stop(report: Report, why: str) -> None:
    """Say in the report that its step stopped, unless it has its result: a
    step that is running, or /apply (which posts nothing before its result)."""
    if report.status == "running" or report.step == "apply" and report.status != "pass":
        report.write("stopped", stopped_report(report.step, report.state.get("progress", ""), why, run_url()))


def run(step: str, pr: str) -> int:
    """Run the step. If it fails before its report is final, the report says why."""
    report = Report.load(pr, step)
    try:
        {"check": run_check, "audit": run_audit, "eval": run_eval, "apply": run_apply}[step](pr, report)
    except (Exception, SystemExit) as e:  # noqa: BLE001 -- the report says why
        traceback.print_exc()
        stop(report, reason(step, e))
        return 1
    return 0


def stopped(step: str, pr: str) -> int:
    """After a failed or cancelled job whose `start` succeeded: if this run did
    not finish its report, say that it stopped."""
    report = Report.load(pr, step)
    ours = report.state.get("run") == os.environ["GITHUB_RUN_ID"]
    if ours != (step == "apply"):  # a report of /apply that is ours is finished
        stop(report, f"The run failed or was cancelled.\n\nComment `/{step}` to run it again.")
    return 0


def main(args: list[str]) -> int:
    command, *rest = args if args and args[0] in ("start", "stopped") else ("run", *args)
    if len(rest) != 2 or rest[0] not in STEPS:
        sys.exit(__doc__)
    return {"start": start, "run": run, "stopped": stopped}[command](*rest)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
