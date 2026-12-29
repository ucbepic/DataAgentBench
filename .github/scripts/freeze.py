"""freeze: a fingerprint of a submission's trials (on Harbor Hub), to tell if they changed.

The leaderboard review reads a submission's trials from the Harbor Hub, where
the submitter can still change them. The fingerprint hashes every trial's id,
task, reward, unsure flag and finish time (from the Hub's trial list; nothing
is downloaded). The report of the first passing /check records it (the
freeze), and /audit, /eval and /apply run only while the trials still match it.

Usage (from the repo root):
    python .github/scripts/freeze.py submission.json    # prints the fingerprint
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "harbor" / "audit"))  # the audit's modules, e.g. hub
from hub import submission_trials  # noqa: E402


def _unsure(t: dict):
    return (((t.get("evals") or {}).get("unsure") or {}).get("metrics") or [{}])[0].get("unsure")


def fingerprint(submission: dict) -> str:
    rows = sorted(
        (str(t.get("id") or t.get("_dir")), t.get("task_name"), t.get("reward"), _unsure(t), t.get("finished_at"))
        for t in submission_trials(submission)
    )
    return "sha256:" + hashlib.sha256(json.dumps(rows).encode()).hexdigest()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: freeze.py <submission.json>")
    print(fingerprint(json.loads(Path(sys.argv[1]).read_text())))
