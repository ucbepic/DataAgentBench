"""freeze: a fingerprint of a submission's trials (on Harbor Hub), to tell if they changed.

The leaderboard review reads a submission's trials from the Harbor Hub, where
the submitter can still change them. The fingerprint hashes every trial's id,
task, reward, unsure flag and finish time (from the Hub's trial list; nothing
is downloaded). The static audit's comment records it when the audit passes
(the freeze); /audit and /eval record the fingerprint they ran under, and
/apply publishes only if all of them match the Hub's current one.

Usage (from the repo root):
    python .github/scripts/freeze.py submission.json    # prints the fingerprint
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "harbor" / "audit"))  # the audit's shared modules: hub, static, judge, metrics
from hub import submission_trials  # noqa: E402

MARKER = "dab-freeze"  # the HTML comment the workflows put the fingerprint in


def _unsure(t: dict):
    return (((t.get("evals") or {}).get("unsure") or {}).get("metrics") or [{}])[0].get("unsure")


def fingerprint(submission: dict) -> str:
    rows = sorted(
        (str(t.get("id") or t.get("_dir")), t.get("task_name"), t.get("reward"), _unsure(t), t.get("finished_at"))
        for t in submission_trials(submission)
    )
    return "sha256:" + hashlib.sha256(json.dumps(rows).encode()).hexdigest()


def find(text: str) -> str | None:
    """The fingerprint recorded in a comment (the last one, if several)."""
    found = [line.split(MARKER + ":", 1)[1].split("-->")[0].strip()
             for line in text.splitlines() if f"<!-- {MARKER}:" in line]
    return found[-1] if found else None


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: freeze.py <submission.json>")
    print(fingerprint(json.loads(Path(sys.argv[1]).read_text())))
