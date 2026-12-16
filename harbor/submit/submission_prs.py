# Copied from harbor-framework/terminal-bench, leaderboard/src/leaderboard/flows/submission_prs.py
# at commit 8d13a232511b6eb7ce4e2b68ec0decd53df72cc5, under the Apache License 2.0
# (harbor/audit/LICENSE). Changed for DataAgentBench (DAB); see git history.
"""submission_prs: open one PR per submission JSON.

For each submission path, runs the static audit (the same checks as the PR's
workflow), then creates a branch off main containing only that one
submission file, pushes it to `origin` (the submitter's fork, or DAB itself)
and opens a PR into DAB (via `gh`). Because every branch is based on main and
commits a single file, each PR's diff is exactly that one submission.json --
so the PRs are independent and merge in any order. Opening the PR starts the
leaderboard workflow.

The PR body is a plain table of the submission's fields. No other files are
included.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "audit"))
import static  # noqa: E402

UPSTREAM = "ucbepic/DataAgentBench"


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    """Run a command, capturing output; caller checks returncode."""
    return subprocess.run(cmd, text=True, capture_output=True, **kw)


def current_branch() -> str:
    return run(["git", "rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()


def branch_exists(branch: str) -> bool:
    return (
        run(
            ["git", "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"]
        ).returncode
        == 0
    )


def origin_owner() -> str:
    """The GitHub owner of `origin` (the head of the PR)."""
    url = run(["git", "remote", "get-url", "origin"]).stdout.strip()
    m = re.search(r"github\.com[:/]([^/]+)/", url)
    if not m:
        sys.exit(f"origin is not a GitHub repository: {url}")
    return m.group(1)


def require_complete_metadata(subs: list[tuple]) -> None:
    """Exit if any submission has a missing/null required metadata field."""
    problems = []
    for path, content in subs:
        md = json.loads(content).get("metadata", {})
        missing = [f for f in static.REQUIRED_METADATA if not md.get(f)]
        if missing:
            problems.append(f"  {path.name}: {', '.join(missing)}")
    if problems:
        sys.exit(
            "Submissions have unfilled required metadata "
            "(run the `metadata` step first):\n" + "\n".join(problems)
        )


def require_static_audit(subs: list[tuple], ref: str) -> None:
    """Exit, with the report, if a submission fails the static audit."""
    for path, content in subs:
        print(f"  static audit of {path.name} (a few minutes)...", file=sys.stderr)
        sub = json.loads(content)
        result = static.run(sub, ref=ref)
        if not result.passed:
            print(static.render(result, sub, static.context()))
            sys.exit(f"{path.name} failed the static audit; fix it before submitting")


def pr_title(sub: dict) -> str:
    md = sub.get("metadata", {})
    sf = sub.get("source_filter", {})
    model = sf.get("model_name")
    effort = sf.get("reasoning_effort")
    model_part = f"{model} ({effort})" if effort else model
    agent = md.get("agent") or sf.get("agent")
    return f"Leaderboard Submission: {model_part} + {agent}"


def pr_body(sub: dict) -> str:
    md = sub.get("metadata", {})

    def g(key: str) -> str:
        return str(md.get(key)) if md.get(key) else "-"

    team = f"[{md['team']}]({md['team_url']})" if md.get("team_url") else g("team")
    jobs = (
        ", ".join(
            f"[job {i}]({url})" for i, url in enumerate(sub.get("source_jobs", []), 1)
        )
        or "-"
    )
    return (
        "| Model | Effort | Agent [team] | Date | Source jobs |\n"
        "| --- | --- | --- | --- | --- |\n"
        f"| {sub['source_filter'].get('model_name')} | {sub['source_filter'].get('reasoning_effort')} "
        f"| {g('agent')} [{team}] | {g('date')} | {jobs} |\n\n"
        f"{g('description')}"
    )


def open_submission_prs(paths: list[Path], base: str = "main", ref: str = "origin/main",
                        audit: bool = True) -> tuple[list[str], list[str]]:
    """Open one PR per submission file, each on its own branch off `base`.
    Returns (opened, skipped) file names."""
    if run(["gh", "auth", "status"]).returncode != 0:
        sys.exit("`gh` CLI not found or not authenticated; install/login first.")

    # Read all contents up front: committing a file on a branch and switching
    # back to base removes it from the working tree, so we can't rely on the
    # files staying on disk between iterations.
    subs = [(p, p.read_text()) for p in paths]
    require_complete_metadata(subs)
    if audit:
        require_static_audit(subs, ref)
    origin_branch = current_branch()
    owner = origin_owner()

    opened, skipped = [], []
    try:
        for path, content in subs:
            branch = f"submission/{path.stem}"
            if branch_exists(branch):
                print(f"  skip {path.name}: branch {branch} exists", file=sys.stderr)
                skipped.append(path.name)
                continue

            sub = json.loads(content)
            r = run(["git", "switch", "-c", branch, base])
            if r.returncode != 0:
                sys.exit(f"git switch failed for {branch}:\n{r.stderr.strip()}")

            path.write_text(content)  # ensure the file is present on this branch
            run(["git", "add", "--", str(path)])
            run(["git", "commit", "-m", pr_title(sub)])
            push = run(["git", "push", "-u", "origin", branch])
            if push.returncode != 0:
                sys.exit(f"git push failed for {branch}:\n{push.stderr.strip()}")

            pr = run(
                [
                    "gh",
                    "pr",
                    "create",
                    "--repo",
                    UPSTREAM,
                    "--base",
                    "main",
                    "--head",
                    f"{owner}:{branch}",
                    "--title",
                    pr_title(sub),
                    "--body",
                    pr_body(sub),
                ]
            )
            if pr.returncode != 0:
                sys.exit(f"gh pr create failed for {branch}:\n{pr.stderr.strip()}")
            print(f"  opened PR for {path.name}: {pr.stdout.strip()}", file=sys.stderr)
            opened.append(path.name)
    finally:
        run(["git", "switch", origin_branch])
        # Restore the submission files to the working tree.
        for path, content in subs:
            path.write_text(content)

    print(
        f"\nopened {len(opened)} PR(s)"
        + (f", skipped {len(skipped)}" if skipped else ""),
        file=sys.stderr,
    )
    return opened, skipped
