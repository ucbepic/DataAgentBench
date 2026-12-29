"""pr: a submission PR on GitHub: its submission file, and the report of each
review step.

From the PR, the review reads only data: the one submission file it adds. The
state of the review is in the reports: each step has one comment on the PR,
whose first line, hidden from readers, holds the step's status and facts.

Needs `gh` with GH_TOKEN, and GITHUB_REPOSITORY and GITHUB_RUN_ID (GitHub
Actions sets both).
"""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
STEPS = ("check", "audit", "eval", "apply")  # in the order they must pass
SUBMISSION = re.compile(r"submissions/harbor/[A-Za-z0-9._-]+\.json")
BOT = "github-actions[bot]"
STATE = re.compile(r"<!-- dab (\{.*\}) -->")
PROGRESS_SEC = 10  # at least this long between two progress updates
RETRY_SEC = (2, 10, 30)  # the waits before a report is sent again
TIMEOUT_SEC = 60


class Refused(Exception):
    """A step cannot run or finish; the message says why, and what to do."""


def repo() -> str:
    return os.environ["GITHUB_REPOSITORY"]


def gh(path: str, method: str = "GET", **data):
    """The parsed answer of a GitHub API call; for a list, every page of it."""
    items, page = [], 1
    while True:
        paged = f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}" if method == "GET" else path
        done = subprocess.run(["gh", "api", "-X", method, paged, *(["--input", "-"] if data else [])],
                              input=json.dumps(data) if data else None,
                              capture_output=True, encoding="utf-8", timeout=TIMEOUT_SEC)
        if done.returncode != 0:
            raise RuntimeError(f"gh api {method} {path}: {done.stderr.strip()}")
        answer = json.loads(done.stdout) if done.stdout.strip() else None
        if method != "GET" or not isinstance(answer, list):
            return answer
        items += answer
        if len(answer) < 100:
            return items
        page += 1


def git(*args: str, stdin: str | None = None, env: dict | None = None) -> str:
    """The output of a git command in this repository."""
    done = subprocess.run(["git", "-C", str(REPO_ROOT), *args], input=stdin, capture_output=True, encoding="utf-8",
                          env={**os.environ, **(env or {})})
    if done.returncode != 0:
        raise RuntimeError(f"git {args[0]}: {done.stderr.strip()}")
    return done.stdout.strip()


def fetch(pr: str, head: str) -> None:
    """Fetch main (as origin/main) and the PR's head, which must still be `head`."""
    git("fetch", "--quiet", "origin", "+refs/heads/main:refs/remotes/origin/main",
        f"+refs/pull/{pr}/head:refs/remotes/pull/{pr}")
    if git("rev-parse", f"refs/remotes/pull/{pr}") != head:
        raise Refused("The pull request changed while this command ran. Comment the command again.")


def changed_files(head: str) -> set[str]:
    """Every file that some commit of the PR (at `head`) changes, compared
    with the commit of main it builds on."""
    changed = set()
    for commit in git("rev-list", f"origin/main..{head}").split():
        base = git("merge-base", "origin/main", commit)
        changed |= set(git("diff-tree", "-r", "--no-renames", "--name-only", base, commit).splitlines())
    return changed


def _is_submission(sub) -> bool:
    """True if `sub` has the shape that harbor/submit/cli.py writes."""
    if not isinstance(sub, dict):
        return False
    filters, metadata = sub.get("source_filter"), sub.get("metadata") or {}
    return (isinstance(filters, dict) and isinstance(metadata, dict)
            and {"agent", "agent_version", "model_name", "reasoning_effort"} <= filters.keys()
            and all(v is None or isinstance(v, str) for v in (*filters.values(), *metadata.values())))


def submission(pr: str) -> tuple[dict, str, dict]:
    """The PR (GitHub's record), the path of the submission file it adds, and
    the submission. Raises Refused if the PR does anything else."""
    pull = gh(f"repos/{repo()}/pulls/{pr}")
    if pull["base"]["ref"] != "main":
        raise Refused("A submission PR must be opened against main.")
    files = gh(f"repos/{repo()}/pulls/{pr}/files")
    if len(files) != 1 or files[0]["status"] != "added" or not SUBMISSION.fullmatch(files[0]["filename"]):
        raise Refused("A submission PR must add exactly one new file, submissions/harbor/NAME.json (letters, "
                      f"digits, dots, underscores and hyphens), and change nothing else. This PR changes {len(files)} "
                      "file(s).")
    path, head = files[0]["filename"], pull["head"]["sha"]
    # /apply makes the PR's commits part of main's history, where the audit
    # trusts (and runs) the tasks of every commit.
    fetch(pr, head)
    if changed_files(head) - {path}:
        raise Refused("Some commits of this PR change other files. Open a new pull request from DAB's main with only "
                      "the submission file.")
    try:
        sub = json.loads(base64.b64decode(gh(f"repos/{repo()}/contents/{path}?ref={head}")["content"]))
    except ValueError:
        sub = None
    if not _is_submission(sub):
        raise Refused("The submission file is not one that harbor/submit/cli.py makes.")
    return pull, path, sub


@dataclass
class Report:
    """A step's report: its one comment on the PR. `state` holds the step, its
    status (running, then pass, fail or stopped), the GitHub run that wrote it,
    and the step's facts, which stay until they are replaced."""
    pr: str
    step: str
    id: int | None = None
    url: str | None = None
    body: str = ""  # without the state's line
    state: dict = field(default_factory=dict)
    _sent: float = float("-inf")

    @classmethod
    def load(cls, pr: str, step: str) -> Report:
        """The step's latest report on the PR, or an empty one."""
        report = cls(pr, step)
        for comment in gh(f"repos/{repo()}/issues/{pr}/comments"):
            state, body = parse(comment.get("body") or "")
            if (comment.get("user") or {}).get("login") == BOT and state.get("step") == step:
                report = cls(pr, step, comment["id"], comment["html_url"], body, state)
        return report

    @property
    def status(self) -> str | None:
        return self.state.get("status")

    def write(self, status: str, body: str, **facts) -> None:
        """Post the report, or edit it in place."""
        self._set(status, body, facts)
        for wait in (*RETRY_SEC, None):
            try:
                return self._send()
            except (RuntimeError, subprocess.TimeoutExpired):
                if wait is None:
                    raise
                time.sleep(wait)

    def progress(self, body: str, **facts) -> None:
        """Show how far a running step is, now and then. A failed update does
        not stop the step."""
        if time.monotonic() - self._sent < PROGRESS_SEC:
            return
        self._set("running", body, facts)
        try:
            self._send()
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            print(f"progress not posted: {e}", file=sys.stderr)

    def _set(self, status: str, body: str, facts: dict) -> None:
        self.body = body
        self.state = {**self.state, "step": self.step, "status": status, "run": os.environ["GITHUB_RUN_ID"], **facts}

    def _send(self) -> None:
        self._sent = time.monotonic()
        body = f"<!-- dab {json.dumps(self.state)} -->\n{self.body}"
        if self.id:
            gh(f"repos/{repo()}/issues/comments/{self.id}", "PATCH", body=body)
        else:
            posted = gh(f"repos/{repo()}/issues/{self.pr}/comments", "POST", body=body)
            self.id, self.url = posted["id"], posted["html_url"]


def parse(comment: str) -> tuple[dict, str]:
    """A comment's state, if its first line is one (else {}), and its text."""
    first, _, rest = comment.partition("\n")
    found = STATE.fullmatch(first.rstrip("\r"))
    try:
        return (json.loads(found[1]), rest) if found else ({}, comment)
    except ValueError:
        return {}, comment


def require(pr: str, step: str, head: str) -> dict[str, Report]:
    """The reports of the steps before `step`. Raises Refused unless each one
    passed, and /check passed for the PR's present commit."""
    reports = {earlier: Report.load(pr, earlier) for earlier in STEPS[:STEPS.index(step)]}
    for earlier, report in reports.items():
        if report.status != "pass":
            raise Refused(f"The latest `/{earlier}` did not pass." if report.status == "fail"
                          else f"`/{earlier}` is still running." if report.status == "running"
                          else f"Comment `/{earlier}` first.")
        if earlier == "check" and report.state.get("head") != head:
            raise Refused("The pull request changed after `/check`. Comment `/check` again.")
    return reports
