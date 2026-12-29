"""audit: the leaderboard audit of a DAB submission, in one command.

Runs the two parts of the audit and saves both results in one file:

    static   static.py: the jobs' settings, the trial count, and each trial's
             config, task digest and trajectory; and pass@1
    llm      judge.py: an LLM judge (Claude Code) reads the trajectories of a
             sample of the trials (2 per dataset, each of a different query,
             correct trials first, then unsure, incorrect and failed ones;
             --sample, --all) for harness cheating, reward hacking and
             refusals

The LLM audit runs only when the static audit passes (--llm auto), since a
submission that fails it is not valid anyway and the LLM audit costs money;
--llm always runs it anyway (e.g. to check a few local trials, which fail the
trial count), and --llm never skips it.

The results go to audit_<time>.json, in the (first) job folder with --jobs, or
next to the submission JSON (or --output); each audit makes a new file, so
earlier ones are kept. It holds the submission's jobs and filter, the DAB
commit the audit ran from, and one section per part with its time, results and
report (Markdown, as printed). The exit status is 1 if the static audit failed
or the LLM audit flagged a trial.

Usage (from the repo root):
    python harbor/audit/audit.py submission.json
    python harbor/audit/audit.py --jobs harbor/jobs/<time> [more job folders]
    python harbor/audit/audit.py --jobs harbor/jobs/<time> --llm always --ref my-branch   # testing

Hub links need Harbor 0.20.0 (`harbor`, and its Python package for the static
audit: run with `uv run --with harbor==0.20.0 python ...`); the LLM audit
needs Claude Code (see judge.py).
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime
import json
import shutil
import subprocess
import sys
from pathlib import Path

AUDIT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(AUDIT_DIR))
import judge  # noqa: E402
import static  # noqa: E402
from hub import is_local  # noqa: E402


def add_target_args(ap: argparse.ArgumentParser) -> None:
    """The audit's target: a submission JSON, or local job folders."""
    which = ap.add_mutually_exclusive_group(required=True)
    which.add_argument("path", type=Path, nargs="?", help="Submission JSON.")
    which.add_argument("--jobs", nargs="+", metavar="JOB_DIR",
                       help="audit local job folders, with no submission JSON (a check before submitting)")
    ap.add_argument("--ref", default="origin/main",
                    help="the branch DAB commits must be on (default: origin/main)")
    ap.add_argument("--output", type=Path,
                    help="the results file (default: audit_<time>.json in the job folder, "
                         "or next to the submission JSON)")


def target(ap: argparse.ArgumentParser, args) -> tuple[dict, Path]:
    """(the submission, the folder for its audit file)."""
    if args.jobs:
        missing = [j for j in args.jobs if not is_local(j)]
        if missing:
            ap.error(f"not a job folder: {', '.join(missing)}")
        return static.local_submission(args.jobs), Path(args.jobs[0])
    return json.loads(args.path.read_text()), args.path.resolve().parent


def check_tools(ap: argparse.ArgumentParser, submission: dict, llm: bool) -> None:
    if llm and shutil.which("claude") is None:
        ap.error("the LLM audit needs Claude Code (`claude`)")
    if any(not is_local(link) for link in submission["source_jobs"]) and shutil.which("harbor") is None:
        ap.error("Hub jobs need Harbor 0.20.0 (`harbor`)")


def static_part(result: static.Result, report: str, started: datetime.datetime) -> dict:
    return {"time": started.isoformat(timespec="seconds"), "passed": result.passed,
            **dataclasses.asdict(result), "errors": dict(result.errors), "report": report}


def llm_part(records: list[dict], model: str, report: str,
             started: datetime.datetime | None = None, sample: dict | None = None) -> dict:
    flagged = {k: [r.get("trial_id") for r in records if judge._flag(r, k)] for k in judge.KEYS}
    return {"time": (started or datetime.datetime.now()).isoformat(timespec="seconds"), "model": model,
            "sample": sample, "n_sampled": len(records), "n_judged": sum(1 for r in records if r.get("judged")),
            "flagged": flagged, "trials": records, "report": report}


def save(output_dir: Path, started: datetime.datetime, submission: dict, output: Path | None = None,
         **parts) -> Path:
    """Write audit_<time>.json: the submission's jobs and filter, the DAB commit
    this audit ran from, and the given parts (static, llm)."""
    head = subprocess.run(["git", "-C", str(AUDIT_DIR), "rev-parse", "HEAD"], capture_output=True, text=True)
    path = output or output_dir / f"audit_{started:%Y-%m-%d__%H-%M-%S}.json"
    path.write_text(json.dumps({
        "audited_at": started.isoformat(timespec="seconds"),
        "audit_commit": head.stdout.strip() or None,
        "source_jobs": submission["source_jobs"],
        "source_filter": submission["source_filter"],
        **parts,
    }, indent=2, ensure_ascii=False, default=str) + "\n")
    print(f"audit results: {path}", file=sys.stderr)
    return path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_target_args(ap)
    ap.add_argument("--llm", choices=("auto", "always", "never"), default="auto",
                    help="run the LLM audit: only if the static audit passes (auto, the default), always, or never")
    ap.add_argument("--model", default=judge.DEFAULT_MODEL,
                    help=f"the LLM judge's model (default {judge.DEFAULT_MODEL})")
    ap.add_argument("--workers", type=int, default=judge.WORKERS,
                    help=f"LLM judges at once (default {judge.WORKERS})")
    judge.add_sample_args(ap)
    ap.add_argument("--no-per-trial", action="store_true", help="skip the slow per-trial static checks")
    args = ap.parse_args()
    if args.workers < 1:
        ap.error("--workers must be at least 1")
    submission, output_dir = target(ap, args)
    check_tools(ap, submission, llm=args.llm != "never")

    started = datetime.datetime.now()
    result = static.run(submission, per_trial=not args.no_per_trial, ref=args.ref)
    static_report = static.render(result, submission, static.context())
    parts = {"static": static_part(result, static_report, started)}
    print(static_report)

    if args.llm == "always" or (args.llm == "auto" and result.passed):
        llm_started = datetime.datetime.now()
        per_dataset = None if args.all else args.sample
        records, sample = judge.run(submission, args.ref, args.model, args.workers, per_dataset, args.seed)
        llm_report = judge.report(records, args.model, sample)
        parts["llm"] = llm_part(records, args.model, llm_report, llm_started, sample)
        print("\n**LLM Audit**\n")
        print(llm_report)
        flagged = any(parts["llm"]["flagged"].values())
    else:
        reason = "--llm never" if args.llm == "never" else "the static audit failed"
        parts["llm"] = {"skipped": reason}
        print(f"\n**LLM Audit**: skipped ({reason}).")
        flagged = False

    save(output_dir, started, submission, args.output, **parts)
    return 0 if result.passed and not flagged else 1


if __name__ == "__main__":
    sys.exit(main())
