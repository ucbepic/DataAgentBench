# Copied from harbor-framework/terminal-bench, leaderboard/src/leaderboard/ci/apply.py
# at commit 8d13a232511b6eb7ce4e2b68ec0decd53df72cc5, under the Apache License 2.0
# (harbor/audit/LICENSE). Changed for DataAgentBench (DAB); see git history.
"""apply: publish a reviewed submission (/apply).

Reads the /eval report, where every unsure answer is checked correct or
incorrect, and the /eval records (eval.json). Writes into the submission JSON
its `eval` (each answered trial's final reward), `audit` (the frozen
fingerprint and links to the reports) and the recomputed `metrics`, and
prints the /apply report comment. No hub mutation -- the submission JSON is
the record.

The /audit report is read only to make sure no trial in it is still checked
(confirmed cheating rejects the whole submission, so it never reaches here).

Usage (from the repo root):
    FROZEN=... STATIC_COMMENT_URL=... AUDIT_COMMENT_URL=... EVAL_COMMENT_URL=... \
    python .github/scripts/apply.py \
        <audit-comment.md> <eval-comment.md> <eval.json> <submission.json>
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "harbor" / "audit"))  # the audit's shared modules: hub, static, judge, metrics
from evaluate import decisions, undecided  # noqa: E402
from judge import confirmed  # noqa: E402
from metrics import RESOURCE_HEADERS, format_resource_cells, write_submission_results  # noqa: E402

def final_rewards(eval_records: list[dict], correct_unsure: set[str]) -> dict[str, int | None]:
    """Each trial's final reward: 1 correct, 0 incorrect, None failed; an
    unsure answer is 1 only if a maintainer checked it correct."""
    reward = {"correct": 1, "incorrect": 0, "failed": None}
    return {r["trial_id"]: (int(r["trial_id"] in correct_unsure) if r["verdict"] == "unsure" else reward[r["verdict"]])
            for r in eval_records}


def _metric(m: dict | None) -> str:
    if not m or m.get("pass_at_1") is None:
        return "—"
    return f"{100 * m['pass_at_1']:.1f}%"


def render_comment(submission: dict, before: dict | None, after: dict, n_unsure_correct: int) -> str:
    """Bold header, pass@1 before -> after, then the Submission Summary table.
    {{RUN_URL}}, {{COMMIT_URL}} and {{SHA7}} are stamped by the workflow."""
    md = submission.get("metadata") or {}
    sf = submission.get("source_filter") or {}
    head = f"**Applied**, with {n_unsure_correct} unsure answer(s) judged correct"
    deltas = f"pass@1 {_metric(before)} → {_metric(after)}"
    resources = " | ".join(format_resource_cells(after))
    team = f"[{md['team']}]({md['team_url']})" if md.get("team_url") else md.get("team")
    summary = (
        "**Submission Summary**\n"
        "| Model | Effort | Agent [team] | Date | pass@1 | " + " | ".join(RESOURCE_HEADERS)
        + " |\n|" + " --- |" * (5 + len(RESOURCE_HEADERS)) + "\n"
        f"| {sf.get('model_name')} | {sf.get('reasoning_effort')} | {md.get('agent')} [{team}] | {md.get('date')} "
        f"| {_metric(after)} | {resources} |"
    )
    footer = (
        '<sub><a href="{{RUN_URL}}">Ran</a>; published at <a href="{{COMMIT_URL}}"><code>{{SHA7}}</code></a> '
        "with `eval`, `audit` and `metrics`. This PR is closed.</sub>"
    )
    return "\n\n".join([head, deltas, summary, footer])


def main() -> None:
    if len(sys.argv) != 5:
        sys.exit("usage: apply.py <audit-comment.md> <eval-comment.md> <eval.json> <submission.json>")
    audit_path, eval_comment_path, eval_path, sub_path = map(Path, sys.argv[1:])
    submission = json.loads(sub_path.read_text())
    before = submission.get("metrics")

    if confirmed(audit_path.read_text()):
        sys.exit("the /audit report still has checked (confirmed) trials: the submission is rejected")
    eval_comment = eval_comment_path.read_text()
    if undecided(eval_comment):
        sys.exit(f"unsure answers without a decision: {', '.join(undecided(eval_comment))}")
    correct_unsure = {t for t, boxes in decisions(eval_comment).items() if boxes == {"correct"}}
    eval_data = json.loads(eval_path.read_text())
    submission["eval"] = {
        "time": eval_data.get("time"),
        "ensemble": eval_data.get("ensemble"),
        "spot_check": eval_data.get("spot_check"),
        "comment_url": os.environ.get("EVAL_COMMENT_URL"),
        "unsure_judged_correct": sorted(correct_unsure),
        "rewards": final_rewards(eval_data["trials"], correct_unsure),
    }
    submission["audit"] = {
        "frozen": os.environ.get("FROZEN"),
        "static_report": os.environ.get("STATIC_COMMENT_URL"),
        "llm_report": os.environ.get("AUDIT_COMMENT_URL"),
    }
    write_submission_results(submission)
    sub_path.write_text(json.dumps(submission, indent=2) + "\n")

    print(render_comment(submission, before, submission["metrics"], len(correct_unsure)))


if __name__ == "__main__":
    main()
