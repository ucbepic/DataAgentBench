# Copied from harbor-framework/terminal-bench, leaderboard/src/leaderboard/flows/display_metadata.py
# at commit 8d13a232511b6eb7ce4e2b68ec0decd53df72cc5, under the Apache License 2.0
# (harbor/audit/LICENSE). Changed for DataAgentBench (DAB); see git history.
"""display_metadata: fill a submission's metadata, the submitter's answers.

`filter` scaffolds each submission's `metadata` block with null fields. This
flow fills them: the agent's name, the team (and an optional link to it), a
short description of the agent, and the date (today).

Values come from the options, else from a prompt at the terminal. With no
terminal and a missing value the run fails rather than hanging.
"""

from __future__ import annotations

import datetime
import json
import sys
from pathlib import Path

# (field, prompt, required)
FIELDS = (
    ("agent", "agent name, as the leaderboard shows it", True),
    ("team", "team or organization", True),
    ("team_url", "link to the team (optional, Enter to skip)", False),
    ("description", "one-line description of the agent", True),
)


def _prompt(label: str, required: bool) -> str | None:
    """Read a stripped line from the terminal (non-empty if required)."""
    while True:
        value = input(f"{label}: ").strip()
        if value or not required:
            return value or None
        print("  (required)", file=sys.stderr)


def fill_display_metadata(paths: list[Path], given: dict | None = None) -> None:
    """Fill the metadata of each submission file in place. `given` holds the
    values passed as options; the rest are asked for at the terminal, once
    for all the files."""
    values = {k: v for k, v in (given or {}).items() if v}
    subs = [(p, json.loads(p.read_text())) for p in paths]
    for field, label, required in FIELDS:
        current = {s.get("metadata", {}).get(field) for _, s in subs} - {None}
        if field in values or (len(current) == 1 and all(s.get("metadata", {}).get(field) for _, s in subs)):
            continue
        if sys.stdin.isatty():
            values[field] = _prompt(f"  {label}", required)
        elif required:
            sys.exit(f"missing --{field.replace('_', '-')} and no terminal to ask for it")

    for path, sub in subs:
        md = sub.setdefault("metadata", {})
        md.update({k: v for k, v in values.items() if v is not None})
        md["date"] = datetime.date.today().isoformat()
        path.write_text(json.dumps(sub, indent=2) + "\n")
        print(f"  filled {path.name}", file=sys.stderr)
