"""pr: what the leaderboard workflows read from a submission PR (via `gh`).

Every workflow runs DAB's own scripts from main; from the PR it reads only
data: the one submission file, and the reports the workflows posted.

    python .github/scripts/pr.py submission <pr> <out.json>   # prints the file's path
    python .github/scripts/pr.py frozen <pr>                  # prints the frozen fingerprint, if any
    python .github/scripts/pr.py unchanged <pr> <sub.json>    # exits 1 unless the trials match it
    python .github/scripts/pr.py require <pr> check [audit [eval]]  # exits 1 unless those steps passed
    python .github/scripts/pr.py report <pr> <header> <out.md>  # prints the report's URL

Needs GH_TOKEN and GITHUB_REPOSITORY (both set in GitHub Actions).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "harbor" / "audit"))  # the audit's shared modules: hub, static, judge, metrics
from evaluate import undecided  # noqa: E402
from judge import confirmed  # noqa: E402
from freeze import find, fingerprint  # noqa: E402

SUBMISSION = re.compile(r"submissions/harbor/[A-Za-z0-9._-]+\.json")
BOT = "github-actions[bot]"


def gh(path: str) -> list | dict:
    """GET a GitHub API path, parsed; for a list, every page of it."""
    items, page = [], 1
    while True:
        sep = "&" if "?" in path else "?"
        out = subprocess.run(["gh", "api", f"{path}{sep}per_page=100&page={page}"],
                             capture_output=True, text=True, check=True)
        data = json.loads(out.stdout)
        if not isinstance(data, list):
            return data
        items += data
        if len(data) < 100:
            return items
        page += 1


def repo() -> str:
    return os.environ["GITHUB_REPOSITORY"]


def submission(pr: str, out: Path) -> str:
    """Write the PR's submission file (at its head) to `out`; its path. Exits
    if the PR does not add or change exactly one file in submissions/harbor/."""
    files = [f for f in gh(f"repos/{repo()}/pulls/{pr}/files") if f["status"] != "removed"]
    subs = [f["filename"] for f in files if f["filename"].startswith("submissions/harbor/")]
    if len(subs) != 1 or not SUBMISSION.fullmatch(subs[0]):
        sys.exit("A submission PR must add exactly one file `submissions/harbor/<name>.json` "
                 "(letters, digits, `.`, `_`, `-`; no subfolders). This PR has: "
                 + (", ".join(f"`{s}`" for s in subs) or "none"))
    head = gh(f"repos/{repo()}/pulls/{pr}")["head"]["sha"]
    raw = subprocess.run(["gh", "api", f"repos/{repo()}/contents/{subs[0]}?ref={head}",
                          "-H", "Accept: application/vnd.github.raw"], capture_output=True, text=True, check=True)
    out.write_text(raw.stdout)
    return subs[0]


def _bot_comments(pr: str) -> list[dict]:
    return [c for c in gh(f"repos/{repo()}/issues/{pr}/comments") if (c.get("user") or {}).get("login") == BOT]


def frozen(pr: str) -> str | None:
    """The fingerprint the static audit froze (from the dab-check sticky comment only)."""
    marker = f"Sticky Pull Request Comment{HEADERS['check']}"
    found = [f for c in _bot_comments(pr)
             if marker in (body := c.get("body") or "") and (f := find(body))]
    return found[-1] if found else None


def unchanged(pr: str, sub: Path) -> str:
    """The frozen fingerprint, if the submission's trials still match it;
    else exits with the reason."""
    was = frozen(pr)
    if not was:
        sys.exit("The trials are not frozen yet: they are frozen when the static audit first passes (`/check`).")
    if fingerprint(json.loads(sub.read_text())) != was:
        sys.exit("The trials changed on the Hub after they were frozen; open a new submission PR.")
    return was


def report(pr: str, header: str, out: Path) -> str | None:
    """Write the latest report posted under a sticky-comment header to `out`; its URL."""
    marker = f"Sticky Pull Request Comment{header}"
    found = [c for c in _bot_comments(pr) if marker in (c.get("body") or "")]
    if not found:
        return None
    out.write_text(found[-1]["body"])
    return found[-1]["html_url"]


# The workflows' sticky-comment headers.
HEADERS = {"check": "dab-check", "audit": "dab-audit", "eval": "dab-eval"}


def require(pr: str, steps: list[str]) -> None:
    """Exit with the reason unless each step passed, in order: the latest
    static audit passed; the /audit report judged every sampled trial and has
    no confirmed (checked) cheating; every unsure answer in the /eval report is
    decided."""
    for step in steps:
        tmp = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / f"require-{step}.md"
        if report(pr, HEADERS[step], tmp) is None:
            sys.exit(f"run `/{step}` first.")
        body = tmp.read_text()
        if step == "check" and "✅ **Static Audit** [PASS]" not in body:
            sys.exit("the latest static audit did not pass (`/check`).")
        if step == "audit" and "**Not judged" in body:
            sys.exit("the latest `/audit` left trials not judged; run `/audit` again.")
        if step == "audit" and (found := confirmed(body)):
            sys.exit(f"the `/audit` report has {len(found)} checked (confirmed) trial(s), so the submission "
                     "is rejected: close the PR. If they are false positives, uncheck them and try again.")
        if step == "eval" and (left := undecided(body)):
            sys.exit(f"{len(left)} unsure answer(s) in the `/eval` report have no decision: "
                     "check **correct** or **incorrect** for each.")


def main() -> int:
    cmd, *args = sys.argv[1:] or [""]
    if cmd == "submission" and len(args) == 2:
        print(submission(args[0], Path(args[1])))
    elif cmd == "frozen" and len(args) == 1:
        print(frozen(args[0]) or "")
    elif cmd == "unchanged" and len(args) == 2:
        print(unchanged(args[0], Path(args[1])))
    elif cmd == "require" and len(args) >= 2 and set(args[1:]) <= set(HEADERS):
        require(args[0], args[1:])
    elif cmd == "report" and len(args) == 3:
        url = report(args[0], args[1], Path(args[2]))
        if url is None:
            return 1
        print(url)
    else:
        sys.exit(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
