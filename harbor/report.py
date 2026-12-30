"""Report a Harbor job of DAB tasks (harbor/run.py prints it after each run).

Prints two parts:
  1. Answers the judge could not decide (unsure), to check by hand: dataset/query/run, question,
     ground truth, agent answer. In a terminal, one short block per answer,
     each line cut to the terminal's width; in Markdown, a table.
  2. pass@1 per dataset (the average over its trials), with an unsure or
     failed trial counted as 0; the overall pass@1 is the mean over datasets.

The verdicts come from the run itself (each trial's verifier/reward.json), or,
given a scores_<time>.json that eval/eval.py wrote, from that re-evaluation.

Usage (from the repo root):
    python harbor/report.py harbor/jobs/<job>                      compact, for a terminal
    python harbor/report.py harbor/jobs/<job> --markdown           Markdown, for a PR comment
    python harbor/report.py harbor/jobs/<job>/scores_<time>.json   the re-evaluation's verdicts
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MARKDOWN_CELL = 1000  # only very long cells, such as a long table, are cut in Markdown
# ANSI colors for the terminal report
BOLD, DIM, RED, GREEN, YELLOW, CYAN = "1", "2", "31", "32", "33", "36"


def read_trials(job_dir: Path) -> list[dict]:
    """One dict per trial: dataset, query, run, trial, reward, unsure, answer (None if it failed)."""
    trials = []
    for trial_dir in sorted(p for p in job_dir.iterdir() if (p / "result.json").exists()):
        name = json.loads((trial_dir / "result.json").read_bytes())["task_name"]  # e.g. agnews-query2
        task, _, number = name.rpartition("-query")
        dataset = next((d.name.removeprefix("query_") for d in REPO_ROOT.glob("query_*")
                        if d.name.removeprefix("query_").lower() == task), task)
        verifier = trial_dir / "verifier"
        reward = json.loads((verifier / "reward.json").read_bytes()) if (verifier / "reward.json").exists() else None
        result = json.loads((verifier / "result.json").read_bytes()) if (verifier / "result.json").exists() else {}
        trials.append({"dataset": dataset, "query": number, "run": trial_dir.name.rpartition("__")[2],
                       "trial": trial_dir.name, "reward": reward, "answer": result.get("answer")})
    return trials


def is_trial(folder: Path) -> bool:
    return (folder / "verifier").is_dir() or (folder / "agent").is_dir()


def read_scores(scores_file: Path) -> tuple[list[dict], str]:
    """Trials with the verdicts of a scores_<time>.json, and a line naming its source.

    The scores file sits in the folder eval/eval.py judged: a job, or one of its
    trials (then only that trial is reported). A trial it skipped (no saved
    answer) counts as failed, as in the run.
    """
    data = json.loads(scores_file.read_bytes())
    judged = scores_file.parent
    job_dir = judged.parent if is_trial(judged) else judged
    verdicts = {(a["dataset"], a["query"], a["run"]): a for a in data["answers"]}
    trials = []
    for t in read_trials(job_dir):
        if is_trial(judged) and t["trial"] != judged.name:
            continue
        scored = verdicts.get((t["dataset"], t["query"], t["run"]))
        t["reward"] = None if scored is None else {"reward": int(scored["verdict"] == "correct"),
                                                   "unsure": int(scored["verdict"] == "unsure")}
        if scored is not None:
            t["answer"] = scored["answer"]
        trials.append(t)
    ensemble = data.get("args", {}).get("ensemble", "?")
    return trials, f"Verdicts from {scores_file.name} (ensemble {ensemble})"


def cut(text: str, limit: int, markdown: bool) -> str:
    text = " ".join(str(text).split()) if not markdown else str(text).strip()
    if len(text) > limit:
        text = text[: limit - 3] + "..."
    if markdown:
        text = text.replace("|", "\\|").replace("\n", "<br>")
    return text


def painter(color: bool):
    """paint(text, *codes): text in ANSI colors, or unchanged when color is off."""
    def paint(text: str, *codes: str) -> str:
        return f"\033[{';'.join(codes)}m{text}\033[0m" if color and codes and text else text
    return paint


def table(header: list[str], rows: list[list[str]], markdown: bool, paint=painter(False),
          styles: list[list[tuple]] | None = None) -> str:
    """styles: the color codes of each row's cells (terminal only), applied after padding."""
    if markdown:
        lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
        lines += ["| " + " | ".join(row) + " |" for row in rows]
        return "\n".join(lines)
    widths = [max(len(r[i]) for r in [header] + rows) for i in range(len(header))]
    def fmt(row, row_styles):
        cells = [c.ljust(w) if i < len(row) - 1 else c for i, (c, w) in enumerate(zip(row, widths))]
        return "  ".join(paint(c, *st) for c, st in zip(cells, row_styles)).rstrip()
    styles = styles or [[()] * len(header)] * len(rows)
    return "\n".join([fmt(header, [(BOLD,)] * len(header)), fmt(["-" * w for w in widths], [(DIM,)] * len(header))]
                     + [fmt(r, st) for r, st in zip(rows, styles)])


def use_color() -> bool:
    """Color only on a real terminal, and not when NO_COLOR is set (no-color.org)."""
    return sys.stdout.isatty() and "NO_COLOR" not in os.environ


def report(path: Path, markdown: bool = False, color: bool | None = None) -> str:
    """The report as text, for a job folder or a scores_<time>.json (see read_scores).
    color: ANSI colors in the terminal version (default: use_color())."""
    if path.is_file():
        trials, source = read_scores(path)
    else:
        trials, source = read_trials(path), None
    if not trials:
        return "no trials finished in this job"
    paint = painter(not markdown and (use_color() if color is None else color))
    heading = (lambda t, *codes: f"### {t}") if markdown else (lambda t, *codes: paint(t, BOLD, *codes))
    out = [paint(source, DIM) + "\n"] if source else []

    unsure = [t for t in trials if t["reward"] and t["reward"].get("unsure")]
    out.append(heading(f"Answers the automatic judge is unsure about (to check by humans): {len(unsure)}",
                       YELLOW if unsure else GREEN))
    rows = []
    width = shutil.get_terminal_size((80, 24)).columns
    for i, t in enumerate(unsure, 1):
        qdir = REPO_ROOT / f"query_{t['dataset']}" / f"query{t['query']}"
        fields = [("question", json.loads((qdir / "query.json").read_bytes())),
                  ("ground truth", (qdir / "ground_truth.csv").read_text(encoding="utf-8-sig", errors="replace")),
                  ("agent answer", t["answer"])]
        run_id = f"{t['dataset']}/{t['query']}/{t['run']}"
        if markdown:
            rows.append([run_id] + [cut(v, MARKDOWN_CELL, markdown) for _, v in fields])
        else:
            out.append("\n" + paint(f"[{i}] {run_id}", BOLD, CYAN))
            for name, value in fields:
                label = f"    {name + ':':<14}"
                out.append(paint(label, DIM) + cut(value, max(width - len(label) - 1, 20), markdown))
    if rows:
        out.append(table(["dataset/query/run", "question", "ground truth", "agent answer"], rows, markdown))

    by_dataset = defaultdict(list)
    for t in trials:
        by_dataset[t["dataset"]].append(t)
    rows, styles, means = [], [], []
    for dataset, ts in sorted(by_dataset.items()):
        # A failed trial (no reward) counts as 0.
        mean = sum(t["reward"]["reward"] if t["reward"] else 0 for t in ts) / len(ts)
        means.append(mean)
        n_unsure = sum(bool(t["reward"] and t["reward"]["unsure"]) for t in ts)
        n_failed = sum(t["reward"] is None for t in ts)
        rows.append([dataset, str(len(ts)), str(n_unsure), str(n_failed), f"{mean:.3f}"])
        styles.append([(), (), (YELLOW,) if n_unsure else (DIM,), (RED,) if n_failed else (DIM,), (BOLD,)])
    overall = f"{sum(means) / len(means):.3f}" if means else "-"
    rows.append(["overall pass@1 (average over datasets)", "", "", "", overall])
    styles.append([(BOLD,), (), (), (), (BOLD, GREEN)])
    out.append("")
    out.append(heading("pass@1 per dataset (average over #queries × n trials)"))
    out.append(table(["dataset", "trials", "unsure", "failed", "pass@1"], rows, markdown, paint, styles))
    if unsure:
        out.append("\n" + paint("unsure: counts as 0 here (listed above, to check)", YELLOW))
    if any(t["reward"] is None for t in trials):
        # Markdown needs a blank line to keep the two notes apart.
        out.append(("\n" if markdown or not unsure else "") + paint("failed: counts as 0 here; "
                                 "check its folder for details (the agent or the judge failed)", RED))
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", type=Path, help="a job folder, e.g. harbor/jobs/2026-12-14__10-00-00, "
                        "or a scores_<time>.json that eval/eval.py wrote in a job or trial folder")
    parser.add_argument("--markdown", action="store_true", help="Markdown tables, for a PR comment")
    args = parser.parse_args(argv)
    if not args.path.exists():
        parser.error(f"{args.path} does not exist")
    print(report(args.path, args.markdown))
    return 0


if __name__ == "__main__":
    sys.exit(main())
