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
   re-judged and our verdicts are used. A failed spot check sticks: the /eval
   report records it, and every later /eval of the PR re-judges every answer
   (--rejudge-all).
3. Group 2 is re-judged.

An answer the ensemble is unsure about is listed in the report with a checkbox:
a maintainer checks the box of each answer that is correct, and /apply counts
the others as incorrect.

Usage (from the repo root; Hub links need the `harbor` package, as in
harbor/audit/static.py):
    python .github/scripts/evaluate.py submission.json --output eval.json > eval.md
    python .github/scripts/evaluate.py --jobs harbor/jobs/<job>   # local jobs
"""

from __future__ import annotations

import argparse
import csv
import datetime
import json
import random
import re
import secrets
import sys
import tempfile
from collections import Counter
from collections.abc import Callable
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "harbor" / "audit"))  # the audit's modules: hub, static, judge, metrics, text
sys.path.insert(0, str(REPO))

from eval.eval import ENSEMBLE, cut_answer, evaluate  # noqa: E402
from hub import download_trials, is_local, job_config, submission_trials  # noqa: E402
from judge import _trial_url, trial_kind  # noqa: E402
from metrics import compute_metrics, task_dataset, task_label  # noqa: E402
from static import local_submission, uses_default_judge  # noqa: E402
from text import escape_html, one_line, shorten  # noqa: E402

SPOT_CHECK = 100  # answers of group 1 that are re-judged
# A GitHub comment holds 65,536 characters. The rest is for what review.py
# adds to the report, and for the boxes a maintainer checks.
MAX_REPORT = 64_000
SHOWN = (None, 1000, 500, 250, 120, 60)  # characters shown of each text, until the report fits
TRIAL_LINK = re.compile(r'<td><a href="[^"]*/trials/([^"/]+)">')  # a row's first cell
BOX = re.compile(r"- \[([ xX])\]")
COLUMN_NAME = re.compile(r"[A-Za-z]\w*")
NUMBER = re.compile(r"-?\d+(\.\d+)?")


def _spelling() -> dict[str, str]:
    """Task-name dataset (lowercase) -> its query_<Dataset> folder name."""
    return {d.name.removeprefix("query_").lower(): d.name.removeprefix("query_") for d in REPO.glob("query_*")}


def _answer(trial_dir: Path) -> str | None:
    saved = trial_dir / "verifier" / "result.json"
    return json.loads(saved.read_text()).get("answer") if saved.exists() else None


def _qid(task_name: str, spelling: dict[str, str]) -> str:
    """A task's query, as eval/ names it: patents-query1 -> PATENTS/1."""
    dataset, _, query = task_name.rpartition("-query")
    return f"{spelling.get(dataset, dataset)}/{query}"


def _read_answers(trials: list[dict], download_dir: Path) -> dict[str, str | None]:
    """Each trial's saved answer (None if it has none), downloading Hub trials.
    Exits if a download fails: a missing download is not a missing answer."""
    folders = {t["id"]: Path(t["_dir"]) for t in trials if t.get("_dir")}
    hub_ids = [t["id"] for t in trials if not t.get("_dir")]
    if hub_ids:
        folders |= download_trials(hub_ids, download_dir)
    lost = [trial_id for trial_id, folder in folders.items() if folder is None]
    if lost:
        sys.exit(f"Could not download {len(lost)} trial(s), e.g. {lost[0]}.")
    return {trial_id: _answer(folder) for trial_id, folder in folders.items()}


def run(submission: dict, download_dir: Path, workers: int = 10, rejudge_all: bool = False,
        seed: int | None = None, progress: Callable[[str], None] = lambda text: None) -> tuple[list[dict], dict]:
    """One record per trial: trial_id, job_id, task_name, group (none, 1, 2),
    submitted (the submitter's verdict), source (no answer, verifier or
    rejudged), verdict and answer. Also the spot check: seed, the sampled
    trials with both verdicts, the trials with no answer submitted as correct
    or unsure, and whether it passed (None if it did not run). progress(text)
    is called as the answers are judged."""
    spelling = _spelling()
    records, group1, group2 = [], [], []
    trials = [(link, uses_default_judge(job_config(link)), t) for link in submission["source_jobs"]
              for t in submission_trials({**submission, "source_jobs": [link]})]
    progress(judge_progress(0, len(trials)))
    answers = _read_answers([t for _, _, t in trials], download_dir)
    for link, default, t in trials:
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
    evaluated = len(records) - len(group1) - len(group2)  # the failed trials need no judge

    def judge(recs: list[dict]) -> None:
        nonlocal evaluated
        if not recs:
            return
        print(f"re-judging {len(recs)} answer(s) with {ENSEMBLE}", file=sys.stderr)
        cases = []
        for rec in recs:
            qid = _qid(rec["task_name"], spelling)
            dataset, query = qid.split("/")
            cases.append({"dataset": dataset, "query": query, "answer": cut_answer(qid, rec["answer"])[0]})
        done = evaluate(cases, workers=workers,
                        on_scored=lambda n, _: progress(judge_progress(evaluated + n, len(records))))
        for rec, scored in zip(recs, done):
            rec.update(source="rejudged", verdict=scored["verdict"], votes=scored["votes"])
        evaluated += len(recs)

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
        rest = [r for r in group1 if r["source"] == "verifier"]
        if spot["passed"]:
            evaluated += len(rest)
        else:  # the sample keeps our verdicts; now the rest of group 1
            judge(rest)
    judge(group2)
    return records, spot


def judge_progress(done: int, total: int) -> str:
    return f"{done} / {total} answers evaluated"


def spot_failed(spot: dict) -> bool:
    """True if this spot check failed, or an earlier one did."""
    return spot["forced"] or spot["passed"] is False


def spot_phrase(spot: dict) -> str:
    """The spot check's result in a few words ('' if it had nothing to check)."""
    if spot_failed(spot):
        return "Spot check failed, so every answer was judged again"
    return f"Spot check passed ({len(spot['trials'])} answers)" if spot["passed"] else ""


def _has_header(rows: list[list[str]]) -> bool:
    """True if a ground-truth file's first row names its columns; some files
    have no header. A lone word above other words is an item of a list."""
    first, rest = rows[0], rows[1:]
    return bool(rest) and all(map(COLUMN_NAME.fullmatch, first)) and (
        len(first) > 1 or "_" in first[0] or bool(NUMBER.fullmatch(rest[0][0])))


def _truth_cell(truth: str, shown: int | None) -> str:
    """A ground-truth file (CSV) as HTML that is easy to read: a value, the
    fields of one record, a numbered list, or a table. Of a long file, the first
    rows, about `shown` characters. One line, for checked()."""
    lines = truth.strip().splitlines()
    rows = list(csv.reader(lines))
    header = rows.pop(0) if _has_header(rows) else []
    if len({len(row) for row in rows}) > 1:  # names with unquoted commas: not columns
        rows, header = [[line] for line in lines], []
    kept, size = [], 0
    for row in rows:
        size += sum(map(len, row))
        if kept and shown is not None and size > shown:
            break
        kept.append([f"<code>{escape_html(shorten(value, shown))}</code>" for value in row])
    names = [escape_html(name) for name in header]
    if len(rows) == 1:
        return "<br>".join([f"{name}: {value}" for name, value in zip(names, kept[0])] or kept[0])
    if len(rows[0]) == 1:
        cell = f"{''.join(names)}<ol>{''.join(f'<li>{value}</li>' for value, in kept)}</ol>"
    else:
        head = f"<tr>{''.join(f'<th>{name}</th>' for name in names)}</tr>" if names else ""
        body = "".join(f"<tr>{''.join(f'<td>{value}</td>' for value in row)}</tr>" for row in kept)
        cell = f"<table>{head}{body}</table>"
    return cell + (f"… and {len(rows) - len(kept)} more" if len(kept) < len(rows) else "")


def _unsure_rows(unsure: list[dict], shown: int | None) -> list[str]:
    """A table row for each unsure answer: its trial, the answer as the judges
    saw it, the ground truth and a checkbox; `shown` characters of each text.
    The table is HTML with blank lines around the box, because GitHub shows no
    checkbox in a Markdown table, nor one with nothing after it (so &nbsp;)."""
    spelling, rows = _spelling(), []
    for r in unsure:
        qid = _qid(r["task_name"], spelling)
        dataset, query = qid.split("/")
        answer, limit = cut_answer(qid, r["answer"])
        answer = one_line(answer) + ("…" if limit else "")
        truth = (REPO / f"query_{dataset}" / f"query{query}" / "ground_truth.csv").read_text(encoding="utf-8-sig")
        label = task_label(r["task_name"])
        trial = f'<a href="{_trial_url(r["job_id"], r["trial_id"])}">{label}</a>' if r.get("hub") \
            else f"{label} {escape_html(r['trial_id'])}"
        rows.append(f"<tr>\n<td>{trial}</td>\n<td><code>{escape_html(shorten(answer, shown))}</code></td>\n"
                    f"<td>{_truth_cell(truth, shown)}</td>\n"
                    "<td>\n\n- [ ] &nbsp;\n\n</td>\n</tr>")
    return rows


def render(records: list[dict]) -> str:
    """The number of trials with each verdict, pass@1, and the unsure answers
    for a maintainer to decide. Exits if they do not fit in one comment."""
    counts = Counter(r["verdict"] for r in records)
    by_task: dict[str, list[int]] = {}
    for r in records:
        by_task.setdefault(r["task_name"], []).append(int(r["verdict"] == "correct"))
    overall, per_dataset = compute_metrics(by_task)
    head = "\n".join([
        "**Result**\n",
        "| # Trials | Correct | Incorrect | Unsure | Failed |\n| ---: | ---: | ---: | ---: | ---: |",
        f"| {len(records)} | {counts['correct']} | {counts['incorrect']} | {counts['unsure']} | {counts['failed']} |\n",
        "<details><summary>Details</summary>\n",
        "| Dataset | Average Pass@1 (tentative) |\n| --- | ---: |",
        *(f"| {dataset} | {score:.1%} |" for dataset, score in per_dataset.items()),
        f"| **Overall** | **{overall:.1%}** |",
        "\n</details>",
    ])
    unsure = sorted((r for r in records if r["verdict"] == "unsure"),
                    key=lambda r: (task_dataset(r["task_name"]), int(r["task_name"].rpartition("-query")[2])))
    if not unsure:
        return head
    for shown in SHOWN:
        report = "\n".join([
            f"{head}\n",
            "**Unsure answers**\n",
            "The judges could not agree on these answers. Check the box of each answer that is correct. "
            "An answer whose box is not checked counts as incorrect.\n",
            "<table>",
            '<tr><th>Trial</th><th width="45%">Agent\'s answer</th><th width="30%">Ground-truth answer</th>'
            "<th>Correct</th></tr>",
            *_unsure_rows(unsure, shown),
            "</table>",
        ])
        if len(report) <= MAX_REPORT:
            return report
    sys.exit(f"The {len(unsure)} unsure answers do not fit in one GitHub comment.")


def checked(report: str) -> tuple[set[str], set[str]]:
    """The trials of the unsure answers that a report lists, and of those whose
    box is checked. It reads only lines that render starts: an answer is one
    line, inside a cell."""
    listed, correct, trial = set(), set(), None
    for line in report.replace("\r\n", "\n").split("\n"):
        if link := TRIAL_LINK.match(line):
            trial = link[1]
            listed.add(trial)
        elif (box := BOX.match(line)) and box[1] != " ":
            correct.add(trial)
    return listed, correct


def save(path: Path, started: datetime.datetime, records: list[dict], spot: dict, report: str) -> None:
    """Write the results to a JSON file, which /apply reads."""
    path.write_text(json.dumps({"time": started.isoformat(timespec="seconds"), "ensemble": ENSEMBLE,
                                "spot_check": spot, "trials": records, "report": report},
                               indent=2, ensure_ascii=False) + "\n")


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
    report = render(records)
    print(f"**Answer Evaluation**\n\n{report}\n\n{spot_phrase(spot)}")
    if args.output:
        save(args.output, started, records, spot, report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
