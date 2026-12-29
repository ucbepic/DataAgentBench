# Copied from harbor-framework/terminal-bench, leaderboard/src/leaderboard/ci/apply.py
# at commit 8d13a232511b6eb7ce4e2b68ec0decd53df72cc5, under the Apache License 2.0
# (harbor/audit/LICENSE). Changed for DataAgentBench (DAB); see git history.
"""apply: what /apply writes for an accepted submission, and how it gets to main.

The submission JSON gets `eval` (each trial's final reward), `audit` (the
frozen fingerprint and links to the reports) and `metrics`; the website gets a
row in docs/data/leaderboards.json. publish() puts both files on main in one
commit, which also merges the PR. No Hub mutation -- the submission JSON is
the record.
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO_ROOT / ".github" / "scripts"), str(REPO_ROOT / "harbor" / "audit"),
                str(REPO_ROOT / "harbor" / "submit")]
from pr import Refused, fetch, gh, git, repo  # noqa: E402
from submission_prs import pr_title  # noqa: E402
from text import escape, one_line  # noqa: E402

BOARD = "docs/data/leaderboards.json"
MODELS = {"google/gemini-3.1-pro-preview": "Gemini 3.1 Pro", "openai/gpt-5.5": "GPT-5.5",
          "anthropic/claude-sonnet-4-6": "Claude Sonnet 4.6"}  # names on the website
MODES = {"query": "q", "description": "d", "hints": "h"}
OUR_TEAM = "EPIC Data Lab"  # the DAB team's name; its rows have scores per dataset
MAINTAINERS = ("OWNER", "MEMBER", "COLLABORATOR")
TEAM_URL = re.compile(r"https?://[\w./~%?=&+-]+", re.ASCII)
PUSH_TRIES = 3
MERGED_SEC = 60  # how long GitHub may take to show the PR as merged
BOT_ID = {f"GIT_{who}_{key}": value for who in ("AUTHOR", "COMMITTER") for key, value in
          (("NAME", "github-actions[bot]"), ("EMAIL", "41898282+github-actions[bot]@users.noreply.github.com"))}


def final_rewards(eval_records: list[dict], correct_unsure: set[str]) -> dict[str, int | None]:
    """Each trial's final reward: 1 correct, 0 incorrect, None failed; an
    unsure answer is 1 only if a maintainer checked it correct."""
    reward = {"correct": 1, "incorrect": 0, "failed": None}
    return {r["trial_id"]: (int(r["trial_id"] in correct_unsure) if r["verdict"] == "unsure" else reward[r["verdict"]])
            for r in eval_records}


def add_results(submission: dict, evaluation: dict, correct_unsure: set[str], frozen: str,
                urls: dict[str, str]) -> None:
    """Write `eval` and `audit` into the submission. `evaluation` is /eval's
    eval.json, and `urls` has each step's report."""
    submission["eval"] = {
        "time": evaluation.get("time"),
        "ensemble": evaluation.get("ensemble"),
        "spot_check": evaluation.get("spot_check"),
        "comment_url": urls["eval"],
        "unsure_judged_correct": sorted(correct_unsure),
        "rewards": final_rewards(evaluation["trials"], correct_unsure),
    }
    submission["audit"] = {
        "frozen": frozen,
        "static_report": urls["check"],
        "llm_report": urls["audit"],
    }


def website_row(submission: dict, evaluation: dict, mode: str, pull: dict) -> dict:
    """The submission's row for the website, without its rank. `mode` is the
    prompt mode /check found, such as query+hints."""
    filters, metadata, metrics = submission["source_filter"], submission["metadata"], submission["metrics"]
    model, effort = filters["model_name"] or "unknown", filters["reasoning_effort"]
    name = MODELS.get(model, model.rsplit("/", 1)[-1])
    # Anyone can write our team's name in a submission.
    ours = metadata["team"] == OUR_TEAM and pull["author_association"] in MAINTAINERS
    return {
        "models": [one_line(f"{name} ({effort})" if effort else name)],
        "agent": one_line(metadata["agent"]),
        "team": one_line(metadata["team"]),
        "mode": [MODES[part] for part in mode.split("+")],
        "n": min(Counter(t["task_name"] for t in evaluation["trials"]).values()),
        "passAt1": metrics["pass_at_1"],
        **({"passAt1PerDataset": metrics["pass_at_1_per_dataset"]} if ours else {}),
        "date": one_line(metadata["date"]),
        "pr": pull["number"],
        "note": one_line(metadata["description"]),
    }


def add_row(board: dict, row: dict, today: str) -> dict:
    """The website's data with the row in the v2.0 leaderboard, in place of an
    earlier row of the same PR, and the rows ranked by pass@1."""
    rows = [r for r in board["overallLeaderboard"]["v2.0"] if r["pr"] != row["pr"]] + [row]
    rows.sort(key=lambda r: -r["passAt1"])
    ranked = [{"rank": rank, **{k: v for k, v in r.items() if k != "rank"}} for rank, r in enumerate(rows, 1)]
    return {**board, "updatedAt": today, "overallLeaderboard": {**board["overallLeaderboard"], "v2.0": ranked}}


def render(submission: dict) -> str:
    """The summary of a submission that is on the leaderboard."""
    filters, metadata, metrics = submission["source_filter"], submission["metadata"], submission["metrics"]
    team, url = escape(metadata["team"]), metadata.get("team_url") or ""
    cells = (escape(filters["model_name"]), escape(filters["reasoning_effort"]),
             f"{escape(metadata['agent'])} [{f'[{team}]({url})' if TEAM_URL.fullmatch(url) else team}]",
             escape(metadata["date"]), metrics["display_pass_at_1"], metrics["display_total_tokens"])
    headers = ("Model", "Effort", "Agent [team]", "Date", "pass@1", "Tokens")
    return "\n".join([
        "**Submission Summary**\n",
        f"| {' | '.join(headers)} |\n|{' --- |' * len(headers)}",
        f"| {' | '.join(cells)} |\n",
        "Submission accepted.",
    ])


def published(pr: str, head: str) -> str | None:
    """The commit on main (as last fetched) that /apply made for this PR, or
    None if the PR is not merged. Raises Refused if it was merged another way."""
    if git("rev-list", "-1", head, "^origin/main"):
        return None
    for line in git("log", "--merges", "--format=%H %P", "origin/main").splitlines():
        commit, *parents = line.split()
        if parents[1:] == [head] and f"Applied from #{pr}." in git("show", "-s", "--format=%B", commit):
            return commit
    raise Refused("The pull request is already merged, but not by `/apply`. Add the submission by hand.")


def _merge_commit(files: dict[str, str], head: str, message: list[str]) -> str:
    """A commit that merges `head` into main but changes only `files` (path ->
    text). Built without a working tree, so nothing else from the PR gets in."""
    with tempfile.TemporaryDirectory() as tmp:
        index = {"GIT_INDEX_FILE": f"{tmp}/index"}
        git("read-tree", "origin/main", env=index)
        for path, text in files.items():
            blob = git("hash-object", "-w", "--stdin", stdin=text)
            git("update-index", "--add", "--cacheinfo", f"100644,{blob},{path}", env=index)
        # The clone has no old blobs; do not download them to check they exist.
        tree = git("write-tree", "--missing-ok", env=index)
    return git("commit-tree", tree, "-p", "origin/main", "-p", head,
               *(arg for part in message for arg in ("-m", part)), env=BOT_ID)


def publish(pull: dict, path: str, submission: dict, row: dict, mode: str, today: str) -> str:
    """Put the submission and its website row on main, in a commit that merges
    the PR; the commit. If the PR is already merged, change nothing."""
    pr, head, author = str(pull["number"]), pull["head"]["sha"], pull["user"]
    message = [f"{one_line(pr_title(submission, mode))} (#{pr})", f"Applied from #{pr}.",
               f"Co-authored-by: {author['login']} <{author['id']}+{author['login']}@users.noreply.github.com>"]
    for tries_left in reversed(range(PUSH_TRIES)):
        fetch(pr, head)
        if commit := published(pr, head):
            return commit
        if git("ls-tree", "origin/main", path):
            raise Refused(f"main already has {path}. Give the file another name, then comment `/check` again.")
        board = add_row(json.loads(git("show", f"origin/main:{BOARD}")), row, today)
        commit = _merge_commit({path: json.dumps(submission, indent=2) + "\n",
                                BOARD: json.dumps(board, indent=2, ensure_ascii=False) + "\n"}, head, message)
        try:
            git("push", "--quiet", "origin", f"{commit}:refs/heads/main")
            return commit
        except RuntimeError:  # main moved: build the commit again on the new main
            if not tries_left:
                raise


def delete_branch(pull: dict) -> None:
    """Delete the merged PR's branch, if it is in this repository and nobody
    pushed to it since. Waits until GitHub shows the PR as merged: without its
    branch, an unmerged PR would be closed."""
    head, deadline = pull["head"], time.monotonic() + MERGED_SEC
    if (head["repo"] or {}).get("full_name") != repo() or head["ref"] == "main":
        return
    while not gh(f"repos/{repo()}/pulls/{pull['number']}")["merged"]:
        if time.monotonic() > deadline:
            raise RuntimeError("GitHub does not show the PR as merged; its branch is kept")
        time.sleep(5)
    branch = f"refs/heads/{head['ref']}"
    git("push", "--quiet", f"--force-with-lease={branch}:{head['sha']}", "origin", f":{branch}")
