"""The judges' requests and votes (eval/eval.py), without calling a model."""

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
from eval.eval import CRITERIA, build_request, parse_response  # noqa: E402
from eval.templates import fill  # noqa: E402

LUNA = "gpt-6-luna"


class LunaTest(unittest.TestCase):
    def test_every_query_is_a_choice_between_right_and_wrong(self):
        for qid, entry in CRITERIA.items():
            criteria = fill(entry["group"], entry["holes"])
            [question] = build_request(qid, "141", "decision", LUNA)["questions"]
            self.assertEqual((question["type"], question["choices"]), ("choice", [
                {"value": "1", "description": criteria["true"]}, {"value": "0", "description": criteria["false"]}]), qid)

    def test_the_vote_is_the_more_likely_choice(self):
        for p, vote in ((0.97, 1), (0.6, 1), (0.5, 0), (0.4, 0)):
            answer = {"type": "choice", "name": "correct",
                      "probabilities": [{"value": "1", "probability": p}, {"value": "0", "probability": 1 - p}]}
            self.assertEqual(parse_response({"answers": [answer]}, "decision", LUNA), (vote, p))
        for answer in ({"type": "refusal", "name": "correct"}, {"type": "choice", "name": "correct"}):
            with self.assertRaises((RuntimeError, ValueError)):
                parse_response({"answers": [answer]}, "decision", LUNA)


if __name__ == "__main__":
    unittest.main()
