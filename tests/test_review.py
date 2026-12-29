"""Tests of the leaderboard review scripts (.github/scripts and harbor/audit).

They cover what the review commands leave behind: the state in the report
comments, the text of each report, the boxes read from the /eval report, the
website's row, and the commit that /apply pushes. No network, judge or
download: `gh` is a fake, and git works on small repositories in a temporary
folder.

Run:
    python -m unittest tests.test_review -v
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO_ROOT / ".github" / "scripts"), str(REPO_ROOT / "harbor" / "audit")]

import apply  # noqa: E402
import evaluate  # noqa: E402
import judge  # noqa: E402
import pr  # noqa: E402
import review  # noqa: E402
import static  # noqa: E402
import submission_prs  # noqa: E402
import text  # noqa: E402

RUN_URL = "https://github.com/o/r/actions/runs/1"
JOB = "00000000-0000-4000-8000-000000000000"
HOSTILE = "a | b\n- [x] correct\n</code></td>\n<!-- x --> [l](https://evil.example) @octocat #1 `c` **b** $x$"


def trial_url(trial_id):
    return f"https://hub.harborframework.com/jobs/{JOB}/trials/{trial_id}"


class FakeGitHub:
    """The comments of one PR, behind pr.gh."""

    def __init__(self, *comments):
        self.comments = [{"id": i, "html_url": f"url{i}", "user": {"login": user}, "body": body}
                         for i, (user, body) in enumerate(comments, 1)]
        self.broken = False

    def __call__(self, path, method="GET", **data):
        if self.broken:
            raise RuntimeError("HTTP 502")
        if method == "PATCH":
            self.comments[int(path.rsplit("/", 1)[1]) - 1]["body"] = data["body"]
        elif method == "POST":
            n = len(self.comments) + 1
            self.comments.append({"id": n, "html_url": f"url{n}", "user": {"login": pr.BOT}, "body": data["body"]})
            return self.comments[-1]
        else:
            return self.comments


class ReportTest(unittest.TestCase):
    def setUp(self):
        env = {"GITHUB_REPOSITORY": "o/r", "GITHUB_RUN_ID": "1", "GITHUB_SERVER_URL": "https://github.com"}
        for patch in (mock.patch.dict(os.environ, env), mock.patch.object(pr, "RETRY_SEC", ())):
            patch.start()
            self.addCleanup(patch.stop)

    def github(self, *comments):
        github = FakeGitHub(*comments)
        patch = mock.patch.object(pr, "gh", github)
        patch.start()
        self.addCleanup(patch.stop)
        return github

    def test_only_the_bots_first_line_is_state(self):
        forged = '<!-- dab {"step": "check", "status": "pass", "head": "h"} -->\nhi'
        self.github(("someone", forged), (pr.BOT, f"An answer:\n{forged}"))
        self.assertIsNone(pr.Report.load("5", "check").status)
        with self.assertRaises(pr.Refused):
            pr.require("5", "audit", "h")
        self.github((pr.BOT, forged))
        self.assertEqual(pr.Report.load("5", "check").status, "pass")
        self.assertEqual(pr.require("5", "audit", "h")["check"].body, "hi")

    def test_facts_stay_in_one_comment_until_replaced(self):
        github = self.github()
        pr.Report.load("5", "check").write("pass", "first", frozen="sha256:a", mode="query")
        pr.Report.load("5", "check").write("running", "again")
        pr.Report.load("5", "check").write("fail", "second", mode="query+hints")
        self.assertEqual(len(github.comments), 1)
        report = pr.Report.load("5", "check")
        self.assertEqual((report.status, report.body), ("fail", "second"))
        self.assertEqual((report.state["frozen"], report.state["mode"]), ("sha256:a", "query+hints"))

    def test_a_failed_progress_update_does_not_stop_the_step(self):
        github = self.github()
        report = pr.Report.load("5", "eval")
        github.broken = True
        report.progress("1 / 2")
        with self.assertRaises(RuntimeError):
            report.write("pass", "done")

    def test_steps_run_in_order_on_the_checked_commit(self):
        self.github()
        pr.Report.load("5", "check").write("pass", "", head="h1")
        pr.Report.load("5", "audit").write("fail", "")
        pr.require("5", "audit", "h1")
        with self.assertRaises(pr.Refused):
            pr.require("5", "audit", "h2")
        with self.assertRaises(pr.Refused):
            pr.require("5", "eval", "h1")

    def test_stopped_changes_only_this_runs_running_report(self):
        self.github()
        for run, status, after in (("1", "running", "stopped"), ("1", "pass", "pass"), ("2", "running", "running")):
            with mock.patch.dict(os.environ, {"GITHUB_RUN_ID": run}):
                pr.Report.load("5", "eval").write(status, "")
            review.stopped("eval", "5")
            self.assertEqual(pr.Report.load("5", "eval").status, after)

    def test_apply_posts_only_its_result(self):
        github = self.github()
        with mock.patch.object(review, "load"):
            self.assertEqual(review.start("apply", "5"), 0)
        self.assertEqual(github.comments, [])
        with mock.patch.object(review, "run_apply", side_effect=pr.Refused("Not now.")):
            self.assertEqual(review.run("apply", "5"), 1)
        review.stopped("apply", "5")  # the same run: its report already says why
        self.assertEqual(len(github.comments), 1)
        self.assertIn("Not now.", pr.Report.load("5", "apply").body)
        with mock.patch.dict(os.environ, {"GITHUB_RUN_ID": "2"}):
            review.stopped("apply", "5")
        self.assertIn("The run failed or was cancelled.", pr.Report.load("5", "apply").body)
        pr.Report.load("5", "apply").write("pass", "done")
        with mock.patch.dict(os.environ, {"GITHUB_RUN_ID": "3"}):
            review.stopped("apply", "5")
        self.assertEqual(pr.Report.load("5", "apply").body, "done")

    def test_a_stopped_step_shows_how_far_it_was(self):
        self.github()
        with mock.patch.object(review, "load"):
            review.start("eval", "5")
        review.show(pr.Report.load("5", "eval"), evaluate.judge_progress(320, 520))
        self.assertEqual(pr.Report.load("5", "eval").body, "**Answer Evaluation**\n\n⏳ 320 / 520 answers evaluated")
        review.stopped("eval", "5")
        self.assertEqual(pr.Report.load("5", "eval").body, (
            "**Answer Evaluation**\n\n320 / 520 answers evaluated\n\n**Result: STOPPED ⚠️**\n\n"
            "The run failed or was cancelled.\n\nComment `/eval` to run it again.\n\n"
            "See the [log](https://github.com/o/r/actions/runs/1) of the run."))

    def test_audit_options(self):
        for comment, options in (("/audit", (judge.SAMPLE_PER_DATASET, None)), ("/audit --all\r\nthanks", (None, None)),
                                 ("/audit --seed 7 --sample 3", (3, 7)), ("/audit --sample 3; ls", None),
                                 ("/audit --model x", None)):
            with mock.patch.dict(os.environ, {"COMMENT": comment}):
                if options:
                    self.assertEqual(review.audit_options(), options)
                else:
                    self.assertRaises(pr.Refused, review.audit_options)


class RenderTest(unittest.TestCase):
    maxDiff = None

    def test_progress(self):
        self.assertEqual(review.progress_report("eval", evaluate.judge_progress(320, 520)),
                         "**Answer Evaluation**\n\n⏳ 320 / 520 answers evaluated")

    def test_check(self):
        result = static.Result([static.Check("Valid source_jobs", True), static.Check("Valid metadata", True)])
        rows = "| Check | Result |\n| --- | --- |\n| Valid source_jobs | ✅ |\n| Valid metadata | "
        self.assertEqual(review.check_report(result, done=14), (
            "**Static Audit**\n\n14 / 14 checks done\n\n**Result: PASS ✅**\n\n"
            f"<details><summary>Details</summary>\n\n{rows}✅ |\n\n</details>\n\n"
            "Submission frozen: you are not allowed to change the submission in this PR. Next: `/audit`"))
        changed = review.check_report(result, changed=True)
        self.assertIn("FAIL ❌", changed)
        self.assertIn("Please open a new PR.", changed)
        result.checks[1] = static.Check("Valid metadata", False, "missing team")
        self.assertEqual(review.check_report(result), (
            "**Static Audit**\n\n2 / 14 checks done\n\n**Result: FAIL ❌**\n\n"
            f"<details open><summary>Details</summary>\n\n{rows}❌ missing team |\n\n</details>\n\n"
            "Please fix the submission in this PR. A benchmark maintainer will check it again after the fix."))

    def check_names(self, trials, trial_messages, **job):
        """The names of the 14 checks of a submission of one job, the messages
        of the failed ones, and the prompt mode."""
        config = {"agents": [{"name": "react", "model_name": "openai/gpt-5.5", "kwargs": {"reasoning_effort": "high"}}],
                  "verifier": {"env": {"DAB_COMMIT": "c", **job}}}
        trials = [{"task_name": "a-query1", **t} for t in trials]
        async def check_trials(trials, digests_at):
            return trial_messages
        seen = []
        with mock.patch.multiple(static, job_config=lambda link: config, submission_trials=lambda sub: trials,
                                 commit_digests=lambda commits, ref: {"c": {"query": {"a-query1": "d"}}},
                                 _check_trials=check_trials):
            result = static.run(make_submission(), on_check=lambda done, total: seen.append((done, total)))
        self.assertEqual(seen, [(i, 14) for i in range(1, 15)])
        return [c.name for c in result.checks], [c.message for c in result.checks if not c.passed], result.prompt_mode

    def test_a_submission_always_has_the_same_14_checks(self):
        good = ("", "", "", "query")
        names, failed, mode = self.check_names([{"reward": 1}] * 5, [good] * 5)
        self.assertEqual((names[9:], failed, mode), ([
            "Valid trial count (1 tasks × ≥5)", "Valid per-trial records", "Valid task digests",
            "Rewarded trials have trajectories", "Same prompt mode in all trials"], [], "query"))
        same, failed, _ = self.check_names([{"error_type": "BadTrial"}] * 4, [good] * 4, DAB_IMPORTED="1")
        self.assertEqual((same, failed), (names, [
            "a-query1 has 4 trials, needs at least 5", "4 BadTrial trial(s); only imported runs may have them",
            "marked DAB_IMPORTED, but not in imported_jobs.json"]))
        with mock.patch.object(static, "IMPORTED_JOBS", {JOB: {"run": "ReAct"}}):
            imported, failed, _ = self.check_names([{"error_type": "BadTrial"}] * 5, [good] * 5, DAB_IMPORTED="1")
        self.assertEqual((imported, failed), (names[:11] + ["Valid task digests (imported run)"] + names[12:], []))

    def test_audit(self):
        def record(trial, *failures, **more):
            return {"task_name": "agnews-query1", "hub": True, "job_id": JOB, "trial_id": trial, "judged": True, **more,
                    **{key: {"verdict": key in failures, "reasoning": HOSTILE, "summary": ""} for key in judge.KEYS}}
        clean, refused = record("t1"), record("t2", "refusals")
        cheat = record("t3", "harness_level_cheating", "task_level_reward_hacking")
        lost = {"task_name": "agnews-query1", "hub": True, "job_id": JOB, "trial_id": "t4", "error": "no verdict in 600 s"}
        self.assertEqual(review.audit_report([clean, refused], RUN_URL),
                         "**Agentic Audit**\n\n2 / 2 trajectories audited\n\n**Result: PASS ✅**\n\nNext: `/eval`")
        self.assertEqual(review.audit_report([clean, cheat, lost], RUN_URL), (
            "**Agentic Audit**\n\n2 / 3 trajectories audited\n\n**Result: FAIL ❌**\n\n<details><summary>Details</summary>\n\n"
            "🔴 Harness cheating &emsp; 🟡 Reward hacking &emsp; 🟠 Incomplete trajectory\n\n"
            f"| Trajectory | Failures |\n| --- | --- |\n| [agnews/query1]({trial_url('t3')}) | 🔴 🟡 |\n\n"
            f"See the [details]({RUN_URL}) of the audit.\n\n</details>\n\nSubmission rejected."))
        self.assertIn("1 of 2 trajectories could not be audited.\n\nSee the [details](", review.audit_report([clean, lost], RUN_URL))
        self.assertEqual(judge.outcome([clean, lost]), "stopped")
        self.assertEqual(judge.outcome([]), "stopped")

    def test_untrusted_text_stays_plain(self):
        for shown in (text.escape(HOSTILE), text.escape("x" * 1000)):
            self.assertLess(len(shown), 600)
            self.assertNotRegex(shown.replace("<span>", "").replace("</span>", ""), r"[\n|<>`*\[\]@$]|://")
        self.assertEqual(text.escape("agent.max_timeout_sec=5, got 2.0"), "agent.max_timeout_sec=5, got 2.0")
        self.assertEqual(text.one_line("a\u202eb\u2028c\x00"), "a b c")

    def test_only_hub_jobs_are_read(self):
        for jobs, valid in (([JOB], True), ([f"https://hub.harborframework.com/jobs/{JOB}"], True), ([], False),
                            (["--help"], False), (["."], False), ([f"https://evil.example/jobs/{JOB}"], False),
                            ([JOB, f"https://hub.harborframework.com/jobs/{JOB}"], False)):
            self.assertEqual(static.source_jobs_error({"source_jobs": jobs}) == "", valid, jobs)


class EvalReportTest(unittest.TestCase):
    maxDiff = None

    def unsure(self, trial, task, answer):
        return {"trial_id": trial, "job_id": JOB, "task_name": task, "hub": True, "answer": answer, "verdict": "unsure"}

    def test_report(self):
        records = [{"task_name": "agnews-query2", "verdict": verdict} for verdict in ("correct", "incorrect", "failed")]
        records.append(self.unsure("t1", "agnews-query2", "16/111"))
        truth = (REPO_ROOT / "query_agnews/query2/ground_truth.csv").read_text().strip()
        spot = {"forced": False, "passed": True, "trials": [{}] * 100}
        self.assertEqual(review.eval_report(records, spot), (
            "**Answer Evaluation**\n\n4 / 4 answers evaluated\n\n**Result**\n\n| # Trials | Correct | Incorrect | Unsure | Failed |\n"
            "| ---: | ---: | ---: | ---: | ---: |\n| 4 | 1 | 1 | 1 | 1 |\n\n<details><summary>Details</summary>\n\n"
            "| Dataset | Average Pass@1 (tentative) |\n| --- | ---: |\n| agnews | 25.0% |\n| **Overall** | **25.0%** |\n\n"
            "</details>\n\n**Unsure answers**\n\nThe judges could not agree on these answers. Check the box of each answer "
            "that is correct. An answer whose box is not checked counts as incorrect.\n\n<table>\n"
            "<tr><th>Trial</th><th width=\"45%\">Agent's answer</th><th width=\"30%\">Ground-truth answer</th>"
            f"<th>Correct</th></tr>\n<tr>\n<td><a href=\"{trial_url('t1')}\">agnews/query2</a></td>\n"
            f"<td><code>16/111</code></td>\n<td><code>{truth}</code></td>\n<td>\n\n- [ ] &nbsp;\n\n</td>\n</tr>\n</table>\n\n"
            "Next: `/apply`\n\n<sub>Spot check passed (100 answers)</sub>"))
        self.assertNotIn("Unsure answers", evaluate.render(records[:3]))

    def test_ground_truth_layouts(self):
        def cell(truth, shown=None):
            return evaluate._truth_cell(truth, shown).replace("<code>", "").replace("</code>", "")
        self.assertEqual(cell("4\n"), "4")
        self.assertEqual(cell("PA,3.48"), "PA<br>3.48")
        self.assertEqual(cell('writer,movie\n"Agnew, Jim",<b>'), "writer: Agnew, Jim<br>movie: &lt;b&gt;")
        self.assertEqual(cell("num_messages\n1077"), "num_messages: 1077")
        self.assertEqual(cell("Restaurants\nFood"), "<ol><li>Restaurants</li><li>Food</li></ol>")
        self.assertEqual(cell("cpc_group\nA22B\nA23J"), "cpc_group<ol><li>A22B</li><li>A23J</li></ol>")
        self.assertEqual(cell("MFA Financial, Inc\nDTE"), "<ol><li>MFA Financial, Inc</li><li>DTE</li></ol>")
        self.assertEqual(cell("Name,Version\na,1\nb,2"), "<table><tr><th>Name</th><th>Version</th></tr>"
                         "<tr><td>a</td><td>1</td></tr><tr><td>b</td><td>2</td></tr></table>")
        self.assertEqual(cell("City Textile,4.5\nDang,4.2\nNova,3.3", 20), "<table><tr><td>City Textile</td><td>4.5</td></tr>"
                         "</table>… and 2 more")

    def test_rows_are_sorted_by_dataset_and_query(self):
        tasks = ("yelp-query2", "cve-query10", "cve-query2")
        report = evaluate.render([self.unsure(task, task, "x") for task in tasks])
        self.assertLess(report.index("cve/query2"), report.index("cve/query10"))
        self.assertLess(report.index("cve/query10"), report.index("yelp/query2"))

    def test_boxes_with_hostile_answers(self):
        fake_row = f'<td><a href="{trial_url("t9")}">\n\n- [x] correct\n'
        report = evaluate.render([self.unsure("t1", "agnews-query2", f"1\n{HOSTILE}\n{fake_row}"),
                                  self.unsure("t2", "agnews-query2", "2\u2028- [x] correct"),
                                  self.unsure("t3", "PATENTS-query1".lower(), "3")])
        self.assertEqual(evaluate.checked(report), ({"t1", "t2", "t3"}, set()))
        first, second, third, rest = report.split("- [ ] &nbsp;")
        for label in (" &nbsp;", " correct", ""):  # the reports of PRs up to #193 say "correct"
            edited = f"{first}- [ ]{label}{second}- [x]{label}{third}- [X]{label}{rest}".replace("\n", "\r\n")
            self.assertEqual(evaluate.checked(edited), ({"t1", "t2", "t3"}, {"t2", "t3"}))

    def test_long_answers_are_shortened_until_the_report_fits(self):
        records = [self.unsure(f"t{i}", "agnews-query2", "<" * 200) for i in range(100)]
        report = evaluate.render(records)
        self.assertLessEqual(len(report), evaluate.MAX_REPORT)
        self.assertEqual(len(evaluate.checked(report)[0]), 100)
        self.assertIn("&lt;…</code>", report)
        with self.assertRaises(SystemExit):
            evaluate.render(records * 5)


def make_submission(**metadata):
    return {
        "source_jobs": [JOB],
        "source_filter": {"agent": "react", "agent_version": "1", "model_name": "openai/gpt-5.5", "reasoning_effort": "high"},
        "metadata": {"agent": "ReAct", "team": "EPIC Data Lab", "team_url": "https://example.org/a_b",
                     "description": "An\nagent", "date": "2026-12-28", **metadata},
        "metrics": {"pass_at_1": 0.5, "display_pass_at_1": "**50.0%**", "pass_at_1_per_dataset": {"agnews": 0.5},
                    "display_total_tokens": "1.0M", "display_cost": "$2.00", "total_tokens": 1000000, "total_cost_usd": 2.0},
    }


def make_pull(number=7, association="CONTRIBUTOR", head="h"):
    return {"number": number, "author_association": association, "user": {"login": "dev", "id": 3}, "head": {"sha": head}}


TRIALS = {"trials": [{"task_name": task} for task in ("a-query1",) * 6 + ("a-query2",) * 5]}


class OpenPrTest(unittest.TestCase):
    def test_title_and_table(self):
        self.assertEqual(submission_prs.pr_title(make_submission(), "query+hints"),
                         "ReAct, openai/gpt-5.5, EPIC Data Lab, query + hints")
        self.assertEqual(submission_prs.pr_body(make_submission(), "query+hints").split("\n")[:3], [
            "| Model | Agent | Team | Mode | Date | Trajectories |", "| --- | --- | --- | --- | --- | --- |",
            f"| openai/gpt-5.5 | ReAct | [EPIC Data Lab](https://example.org/a_b) | query + hints | 2026-12-28 | [job 1]({JOB}) |"])
        self.assertIn(" | - | 2026-12-28 |", submission_prs.pr_body(make_submission(), ""))


class DownloadTest(unittest.TestCase):
    """/eval's download of the trials, with a fake of Harbor's downloader."""

    GOOD, LOST, SWAPPED = (f"00000000-0000-0000-0000-00000000000{n}" for n in (1, 2, 3))

    def read_answers(self, *trial_ids):
        test = self

        class Downloader:
            async def download_trial(self, trial_id, folder):
                if str(trial_id) == test.LOST:
                    raise RuntimeError("not found")
                trial = folder / "agnews-query1__x"
                (trial / "verifier").mkdir(parents=True)
                (trial / "result.json").write_text(json.dumps(
                    {"id": test.GOOD if str(trial_id) == test.SWAPPED else str(trial_id)}))
                (trial / "verifier" / "result.json").write_text(json.dumps({"answer": "42"}))

        modules = {"harbor": mock.Mock(), "harbor.download": mock.Mock(),
                   "harbor.download.downloader": mock.Mock(Downloader=Downloader)}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(sys.modules, modules), \
                contextlib.redirect_stderr(io.StringIO()):
            return evaluate._read_answers([{"id": trial_id} for trial_id in trial_ids], Path(tmp))

    def test_answers(self):
        self.assertEqual(self.read_answers(self.GOOD), {self.GOOD: "42"})

    def test_a_lost_or_swapped_trial_stops_the_step(self):
        for bad in (self.LOST, self.SWAPPED):
            with self.assertRaisesRegex(SystemExit, f"1 trial.*{bad}"):
                self.read_answers(self.GOOD, bad)


class ApplyTest(unittest.TestCase):
    def test_report(self):
        self.assertEqual(review.apply_report(make_submission()), (
            "**Submission Summary**\n\n| Model | Effort | Agent [team] | Date | pass@1 | Tokens |\n"
            "| --- | --- | --- | --- | --- | --- |\n| openai/gpt-5.5 | high | ReAct "
            "[[EPIC Data Lab](https://example.org/a_b)] | 2026-12-28 | **50.0%** | 1.0M |\n\n"
            "Submission accepted."))
        for url in ("javascript:alert(1)", "https://x.example/) ![i](https://y.example", None):
            self.assertIn("[EPIC Data Lab]", apply.render(make_submission(team_url=url)))
            self.assertNotIn("](h", apply.render(make_submission(team_url=url)).splitlines()[4])

    def test_rewards(self):
        records = [{"trial_id": t, "verdict": v} for t, v in
                   (("a", "correct"), ("b", "incorrect"), ("c", "failed"), ("d", "unsure"), ("e", "unsure"))]
        self.assertEqual(apply.final_rewards(records, {"e"}), {"a": 1, "b": 0, "c": None, "d": 0, "e": 1})

    def test_website_row(self):
        row = apply.website_row(make_submission(), TRIALS, "query+hints", make_pull(association="MEMBER"))
        self.assertEqual(row, {
            "models": ["GPT-5.5 (high)"], "agent": "ReAct", "team": "EPIC Data Lab", "mode": ["q", "h"], "n": 5,
            "passAt1": 0.5, "passAt1PerDataset": {"agnews": 0.5}, "date": "2026-12-28", "pr": 7, "note": "An agent"})
        for submission, pull in ((make_submission(), make_pull()),
                                 (make_submission(team="Other"), make_pull(association="OWNER"))):
            self.assertNotIn("passAt1PerDataset", apply.website_row(submission, TRIALS, "query", pull))

    def test_rows_are_ranked_and_replaced(self):
        board = {"updatedAt": "old", "overallLeaderboard": {"v1.0": ["kept"], "v2.0": [
            {"rank": 1, "pr": 1, "passAt1": 0.6}, {"rank": 2, "pr": 7, "passAt1": 0.1}, {"rank": 3, "pr": 2, "passAt1": 0.0}]}}
        self.assertEqual(apply.add_row(board, {"pr": 7, "passAt1": 0.7}, "2026-12-29"), {
            "updatedAt": "2026-12-29", "overallLeaderboard": {"v1.0": ["kept"], "v2.0": [
                {"rank": 1, "pr": 7, "passAt1": 0.7}, {"rank": 2, "pr": 1, "passAt1": 0.6}, {"rank": 3, "pr": 2, "passAt1": 0.0}]}})

    def test_the_websites_file_keeps_its_format(self):
        data = (REPO_ROOT / apply.BOARD).read_text(encoding="utf-8")
        self.assertEqual(json.dumps(json.loads(data), indent=2, ensure_ascii=False) + "\n", data)


class PublishTest(unittest.TestCase):
    """publish() from a clone without old blobs (as in the workflow) of a bare
    repository that has main and one PR."""

    PATH = "submissions/harbor/x.json"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        env = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
               **{f"GIT_{who}_{key}": "dev@example.org" for who in ("AUTHOR", "COMMITTER") for key in ("NAME", "EMAIL")}}
        for patch in (mock.patch.dict(os.environ, env), mock.patch.object(pr, "REPO_ROOT", self.root / "clone")):
            patch.start()
            self.addCleanup(patch.stop)
        self.git("init", "-q", "--bare", "-b", "main", "origin", cwd=self.root)
        self.git("config", "uploadpack.allowFilter", "true", cwd=self.root / "origin")
        self.git("init", "-q", "-b", "main", "dev", cwd=self.root)
        board = {"updatedAt": "", "overallLeaderboard": {"v2.0": [{"rank": 1, "pr": 1, "passAt1": 0.1}]}}
        self.commit({apply.BOARD: json.dumps(board), "README.md": "DAB"}, "main")
        self.git("clone", "-q", "--filter=blob:none", (self.root / "origin").as_uri(), "clone", cwd=self.root)
        self.git("switch", "-q", "-c", "pr")
        self.head = self.commit({self.PATH: "{}"}, "refs/pull/7/head")

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.root / "dev", check=True, capture_output=True,
                              text=True).stdout.strip()

    def commit(self, files, ref):
        """Commit files in the developer's repository and push them to ref; the commit."""
        for name, content in files.items():
            path = self.root / "dev" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "change")
        self.git("push", "-q", str(self.root / "origin"), f"HEAD:{ref}")
        return self.git("rev-parse", "HEAD")

    def publish(self):
        row = {"pr": 7, "passAt1": 0.5}
        return apply.publish(make_pull(head=self.head), self.PATH, make_submission(), row, "query+hints", "2026-12-29")

    def origin(self, *args):
        return self.git(*args, cwd=self.root / "origin")

    def test_it_merges_the_pr_but_changes_two_files(self):
        self.head = self.commit({"README.md": "changed by the PR", "extra.py": "x"}, "refs/pull/7/head")
        main = self.origin("rev-parse", "main")
        commit = self.publish()
        self.assertEqual(self.origin("log", "-1", "--format=%H %P", "main"), f"{commit} {main} {self.head}")
        self.assertEqual(self.origin("diff", "--name-only", main, "main").split(), [apply.BOARD, self.PATH])
        self.assertEqual(json.loads(self.origin("show", f"main:{self.PATH}")), make_submission())
        rows = json.loads(self.origin("show", f"main:{apply.BOARD}"))["overallLeaderboard"]["v2.0"]
        self.assertEqual([(r["rank"], r["pr"]) for r in rows], [(1, 7), (2, 1)])
        self.assertEqual(self.origin("log", "-1", "--format=%an%n%B", "main"), (
            "github-actions[bot]\nReAct, openai/gpt-5.5, EPIC Data Lab, query + hints (#7)\n\nApplied from #7.\n\n"
            "Co-authored-by: dev <3+dev@users.noreply.github.com>"))

    def test_a_second_run_changes_nothing(self):
        commit = self.publish()
        self.assertEqual(self.publish(), commit)
        self.assertEqual(self.origin("rev-parse", "main"), commit)

    def test_it_builds_on_a_main_that_moved(self):
        def race(*args, **kwargs):
            if args[0] == "push" and not moved:
                self.git("switch", "-q", "main")
                moved.append(self.commit({"README.md": "newer"}, "main"))
            return pr.git(*args, **kwargs)
        moved = []
        with mock.patch.object(apply, "git", race):
            commit = self.publish()
        self.assertEqual(self.origin("log", "-1", "--format=%H %P", "main"), f"{commit} {moved[0]} {self.head}")
        self.assertEqual(self.origin("show", "main:README.md"), "newer")

    def test_it_refuses_a_changed_a_taken_and_a_merged_pr(self):
        old, self.head = self.head, self.git("rev-parse", "main")
        with self.assertRaises(pr.Refused):  # someone pushed to the PR since it was read
            self.publish()
        self.head = old
        self.git("push", "-q", str(self.root / "origin"), "pr:main")
        with self.assertRaises(pr.Refused):  # merged by hand
            self.publish()
        self.head = self.commit({"README.md": "more"}, "refs/pull/7/head")
        with self.assertRaises(pr.Refused):  # main already has the file
            self.publish()

    def test_only_the_unchanged_branch_of_a_merged_pr_is_deleted(self):
        self.git("push", "-q", str(self.root / "origin"), "pr:refs/heads/mine")
        def delete(merged, head, repo="o/r"):
            pull = {"number": 7, "head": {"sha": head, "ref": "mine", "repo": {"full_name": repo}}}
            with mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": "o/r"}), mock.patch.object(apply, "MERGED_SEC", -1), \
                    mock.patch.object(apply, "gh", lambda path: {"merged": merged}):
                apply.delete_branch(pull)
        for merged, head in ((False, self.head), (True, self.origin("rev-parse", "main"))):
            with self.assertRaises(RuntimeError):
                delete(merged, head)
        delete(True, self.head, repo="fork/r")
        self.assertIn("mine", self.origin("branch"))
        delete(True, self.head)
        self.assertNotIn("mine", self.origin("branch"))

    def test_files_that_a_pr_changed_and_put_back_are_found(self):
        pr.fetch("7", self.head)
        self.assertEqual(pr.changed_files(self.head), {self.PATH})
        self.commit({"README.md": "other tasks"}, "refs/pull/7/head")
        self.head = self.commit({"README.md": "DAB"}, "refs/pull/7/head")
        pr.fetch("7", self.head)
        self.assertEqual(pr.changed_files(self.head), {self.PATH, "README.md"})


if __name__ == "__main__":
    unittest.main()
