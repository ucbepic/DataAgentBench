"""evaluate: the final verdict of every trial of a submission (/eval).

Each trial gets one of four verdicts: failed, incorrect, unsure, correct.

1. Every trial is downloaded and its saved answer read, with no LLM calls. A
   trial with no answer (or an empty one) is failed, whatever the submitter's
   verdict says. The rest are grouped:
     group 1: judged by the default LLM judge ensemble (the submitter's verdict
              is kept, if the spot check passes);
     group 2: judged any other way, or with no verdict (re-judged).
2. Spot check of group 1: a random sample of SPOT_CHECK answers is re-judged
   with the default ensemble (eval/eval.py, which needs OPENAI_API_KEY and
   Claude Code). If any verdict differs from the submitter's -- or a trial
   with no answer was submitted as correct or unsure -- all of group 1 is
   re-judged and our verdicts are used. A failed spot check sticks: the report
   records it, and the workflow then passes --rejudge-all on every later
   /eval of the PR.
3. Group 2 is re-judged.

An answer the ensemble is unsure about is listed in the report with two
checkboxes, correct and incorrect: a maintainer reads it and checks one.
/apply runs only when every unsure answer has exactly one checked.

Usage (from the repo root):
    python .github/scripts/evaluate.py submission.json --output eval.json > eval.md
    python .github/scripts/evaluate.py --jobs harbor/jobs/<job>   # local jobs
"""

from __future__ import annotations

import argparse
import datetime
import json
import random
import secrets
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE.parents[1] / "harbor" / "audit"))  # the audit's shared modules: hub, static, judge, metrics
sys.path.insert(0, str(REPO))

from eval.eval import ENSEMBLE, cut_answer, evaluate  # noqa: E402
from hub import download_trial, is_local, job_config, submission_trials  # noqa: E402
from judge import _trial_url, trial_kind  # noqa: E402
from static import local_submission, uses_default_judge  # noqa: E402

MARKER = "dab-eval"  # the heading /apply finds the unsure checkboxes under
SPOT_FAILED = "<!-- dab-spot-check: failed -->"  # in the report once a spot check fails
SPOT_CHECK = 100  # answers of group 1 that are re-judged
DOWNLOADS = 8  # trials downloaded at once
ANSWER_SHOWN = 300  # characters of an unsure answer shown in the report


def _spelling() -> dict[str, str]:
    """Task-name dataset (lowercase) -> its query_<Dataset> folder name."""
    return {d.name.removeprefix("query_").lower(): d.name.removeprefix("query_") for d in REPO.glob("query_*")}


def _answer(trial_dir: Path) -> str | None:
    saved = trial_dir / "verifier" / "result.json"
    return json.loads(saved.read_text()).get("answer") if saved.exists() else None


def _read_answers(trials: list[dict], download_dir: Path) -> dict[str, str | None]:
    """Each trial's saved answer (None if it has none), downloading Hub trials.
    Exits if a download fails: a missing download is not a missing answer."""
    def one(t: dict) -> tuple[str, Path | None]:
        if t.get("_dir"):
            return t["id"], Path(t["_dir"])
        return t["id"], download_trial(t["id"], download_dir / t["id"])
    with ThreadPoolExecutor(DOWNLOADS) as pool:
        dirs = dict(pool.map(one, trials))
    lost = [tid for tid, d in dirs.items() if d is None]
    if lost:
        sys.exit(f"could not download {len(lost)} trial(s), e.g. {lost[0]}; run /eval again")
    return {tid: _answer(d) for tid, d in dirs.items()}


def run(submission: dict, download_dir: Path, workers: int = 10, rejudge_all: bool = False,
        seed: int | None = None) -> tuple[list[dict], dict]:
    """One record per trial: trial_id, job_id, task_name, group (none, 1, 2),
    submitted (the submitter's verdict), source (no answer, verifier or
    rejudged), verdict and answer. Also the spot check: seed, the sampled
    trials with both verdicts, the trials with no answer submitted as correct
    or unsure, and whether it passed (None if it did not run)."""
    spelling = _spelling()
    records, group1, group2 = [], [], []
    for link in submission["source_jobs"]:
        default = uses_default_judge(job_config(link))
        trials = submission_trials({**submission, "source_jobs": [link]})
        print(f"reading {len(trials)} trial(s) of {link}", file=sys.stderr)
        answers = _read_answers(trials, download_dir)
        for t in trials:
            answer = answers[t["id"]]
            rec = {"trial_id": t.get("id"), "job_id": t.get("job_id"), "task_name": t.get("task_name"),
                   "hub": not is_local(link), "submitted": trial_kind(t), "answer": answer}
            records.append(rec)
            if not (answer or "").strip():
                rec.update(group=None, source="no answer", verdict="failed")
            elif default and rec["submitted"] != "failed":
                rec.update(group=1, source="verifier", verdict=rec["submitted"])
                group1.append(rec)
            else:
                rec.update(group=2)
                group2.append(rec)

    def judge(recs: list[dict]) -> None:
        if not recs:
            return
        print(f"re-judging {len(recs)} answer(s) with {ENSEMBLE}", file=sys.stderr)
        cases = []
        for rec in recs:
            dataset, _, query = rec["task_name"].rpartition("-query")
            dataset = spelling.get(dataset, dataset)
            cases.append({"dataset": dataset, "query": query,
                          "answer": cut_answer(f"{dataset}/{query}", rec["answer"])[0]})
        for rec, scored in zip(recs, evaluate(cases, workers=workers)):
            rec.update(source="rejudged", verdict=scored["verdict"], votes=scored["votes"])

    seed = secrets.randbits(32) if seed is None else seed
    claimed = [{"trial_id": r["trial_id"], "task_name": r["task_name"], "submitted": r["submitted"], "ours": "failed"}
               for r in records if r["group"] is None and r["submitted"] in ("correct", "unsure")]
    spot = {"seed": seed, "size": SPOT_CHECK, "trials": [], "no_answer": claimed, "passed": None,
            "forced": rejudge_all}
    if rejudge_all:
        judge(group1)
    elif group1 or claimed:
        sample = random.Random(seed).sample(group1, min(SPOT_CHECK, len(group1)))
        judge(sample)
        spot["trials"] = [{"trial_id": r["trial_id"], "task_name": r["task_name"], "submitted": r["submitted"],
                           "ours": r["verdict"]} for r in sample]
        spot["passed"] = not claimed and all(x["submitted"] == x["ours"] for x in spot["trials"])
        if not spot["passed"]:  # the sample keeps our verdicts; now the rest of group 1
            judge([r for r in group1 if r["source"] == "verifier"])
    judge(group2)
    return records, spot


def _link(rec: dict) -> str:
    if rec.get("hub"):
        return f"[`{rec['trial_id'][:8]}`]({_trial_url(rec['job_id'], rec['trial_id'])})"
    return f"`{rec['trial_id']}`"


def _spot_line(spot: dict) -> str:
    if spot["forced"]:
        return f"❌ **Spot check** failed in an earlier `/eval`: every answer was re-judged. {SPOT_FAILED}\n"
    if spot["passed"] is None:
        return "**Spot check**: no answer was judged by the default ensemble, so there was nothing to check.\n"
    n = len(spot["trials"])
    if spot["passed"]:
        return (f"✅ **Spot check**: {n} answer(s) judged by the submitter's default ensemble were re-judged; "
                f"all verdicts matched, so the submitter's verdicts are used. <sub>Seed {spot['seed']}.</sub>\n")
    bad = [x for x in spot["trials"] if x["submitted"] != x["ours"]]
    why = [f"{len(bad)} of {n} re-judged answer(s) got a different verdict"] if bad else []
    if spot["no_answer"]:
        why.append(f"{len(spot['no_answer'])} trial(s) with no answer were submitted as correct or unsure")
    rows = "\n".join(f"| {x['task_name']} | {x['submitted']} | {x['ours']} |" for x in bad + spot["no_answer"])
    return (f"❌ **Spot check**: {'; '.join(why)}, so every answer judged by the default ensemble was "
            f"re-judged and our verdicts are used. <sub>Seed {spot['seed']}.</sub> {SPOT_FAILED}\n\n"
            f"| Task | Submitted | Ours |\n| --- | --- | --- |\n{rows}\n")


def render(records: list[dict], spot: dict) -> str:
    counts = {v: sum(1 for r in records if r["verdict"] == v) for v in ("correct", "incorrect", "unsure", "failed")}
    rejudged = sum(1 for r in records if r["source"] == "rejudged")
    unsure = [r for r in records if r["verdict"] == "unsure"]
    out = ["**Answer Evaluation**\n",
           "| Verdict | Trials |\n| --- | ---: |",
           *(f"| {v} | {n} |" for v, n in counts.items()),
           f"| **Total** | **{len(records)}** |\n",
           _spot_line(spot)]
    if unsure:
        out.append(f"**Unsure answers** <!-- {MARKER} -->\n")
        out.append("The judges could not agree on these answers. For each one, check **correct** or "
                   "**incorrect**; `/apply` runs only when every answer has exactly one checked.\n")
        for r in sorted(unsure, key=lambda r: r["task_name"]):
            answer = " ".join((r.get("answer") or "").split()).replace("`", "'").replace("<!--", "< !--")
            if len(answer) > ANSWER_SHOWN:
                answer = answer[:ANSWER_SHOWN] + "…"
            line = f"- {_link(r)} · {r['task_name']}"
            out.append(line + (f" · `{answer}`" if answer else " · (answer on the Hub)"))
            out += ["  - [ ] correct", "  - [ ] incorrect"]
        out.append("")
    kept = sum(1 for r in records if r["source"] == "verifier")
    no_answer = sum(1 for r in records if r["source"] == "no answer")
    out.append(f"<sub>{no_answer} trial(s) had no answer (failed); {kept} verdict(s) came from the submitter's "
               f"default judge ensemble; {rejudged} answer(s) were re-judged with it (`{ENSEMBLE}`).</sub>")
    return "\n".join(out)


def decisions(comment: str) -> dict[str, set[str]]:
    """Each unsure answer's checked boxes ("correct", "incorrect"), by trial
    id (the full id, from the trial link; for a local trial, the id itself)."""
    out: dict[str, set[str]] = {}
    current, inside = None, False
    for line in comment.splitlines():
        if f"<!-- {MARKER} -->" in line:
            inside = True
        elif inside and line.startswith("**"):
            inside = False
        elif inside and line.startswith("- "):  # an answer
            if "/trials/" in line:
                current = line.split("/trials/", 1)[1].split(")", 1)[0]
            elif "`" in line:
                current = line.split("`")[1]
            else:
                current = None
            if current:
                out[current] = set()
        elif inside and current and line.strip().lower().startswith("- [x]"):  # its boxes
            out[current].add(line.strip()[5:].strip().lower())
    return out


def undecided(comment: str) -> list[str]:
    """The unsure answers without exactly one box checked."""
    return [t for t, boxes in decisions(comment).items() if boxes not in ({"correct"}, {"incorrect"})]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    which = ap.add_mutually_exclusive_group(required=True)
    which.add_argument("path", type=Path, nargs="?", help="Submission JSON.")
    which.add_argument("--jobs", nargs="+", metavar="JOB_DIR", help="local job folders, with no submission JSON")
    ap.add_argument("--output", type=Path, help="write the records and the report to this JSON file")
    ap.add_argument("--workers", type=int, default=10, help="parallel calls per judge model (default 10)")
    ap.add_argument("--rejudge-all", action="store_true",
                    help="re-judge every answer, with no spot check (after a failed spot check)")
    ap.add_argument("--seed", type=int, help="the spot check's sample seed (default: random)")
    args = ap.parse_args()
    submission = local_submission(args.jobs) if args.jobs else json.loads(args.path.read_text())
    started = datetime.datetime.now()
    with tempfile.TemporaryDirectory(prefix="dab-eval-") as tmp:
        records, spot = run(submission, Path(tmp), args.workers, args.rejudge_all, args.seed)
    report = render(records, spot)
    print(report)
    if args.output:
        args.output.write_text(json.dumps({"time": started.isoformat(timespec="seconds"), "ensemble": ENSEMBLE,
                                           "spot_check": spot, "trials": records, "report": report}, indent=2, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
