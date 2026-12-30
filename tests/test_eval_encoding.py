"""The offline judge and report should read UTF-8 Harbor trials in any locale."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestEvalEncoding(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.job = Path(temp.name)
        trial = self.job / "crmarenapro-query1__run1"
        verifier = trial / "verifier"
        verifier.mkdir(parents=True)
        (trial / "result.json").write_text('{"task_name": "crmarenapro-query1"}', encoding="utf-8")
        (verifier / "reward.json").write_text('{"reward": 0, "unsure": 1}', encoding="utf-8")
        self.answer = "Autorité 🗝"
        (verifier / "result.json").write_text(
            json.dumps({"answer": self.answer}, ensure_ascii=False), encoding="utf-8"
        )

    def run_cli(self, *args):
        # Use the locale for files, but keep captured stdout independent of it.
        proc = subprocess.run(
            [sys.executable, "-X", "utf8=0", *args], cwd=ROOT,
            env=dict(os.environ, LC_ALL="C", PYTHONIOENCODING="utf-8"),
            capture_output=True, encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(self.answer, proc.stdout)

    def test_re_evaluation_dry_run(self):
        self.run_cli("-m", "eval.eval", self.job, "--dry-run", "--ensemble", "generation/test:1")

    def test_unsure_answer_in_report(self):
        self.run_cli("harbor/report.py", self.job, "--markdown")
