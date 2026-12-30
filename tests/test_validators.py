"""Sanity checks that every query validator can both accept and reject.

Each query ships its own ``validate.py`` exposing ``validate(llm_output) -> (bool, str)``.
Nothing currently checks those validators, so a validator that accepted any input would
score every agent correct on its query, and one that rejected every input would score
every agent wrong. Neither would be noticed.

Two complementary checks:

* **Negative control.** Every validator must reject refusals that contain no answer and
  no digits. A validator that accepts one cannot tell a correct answer from no answer.
* **Positive control.** Every validator must accept its own ``ground_truth.csv``, rendered
  as an answer-like string. A validator that rejects its own ground truth makes its query
  unpassable, and it also stops the negative control from being satisfiable trivially by
  a validator that always returns False.

Together these bound the validator: it must be able to say yes, and it must be able to
say no. They do not check that it says yes and no in exactly the right places, which
would require labelled agent answers this repo does not ship.

A third, report-only check (``TestAnswerShapeControls``) feeds every validator two
answers that contain the ground truth but are not a clean answer: the ground truth padded
with extra plausible items, and a long dump of numbers. Whether those should fail is a
scoring-policy decision, so by default the test only reports which validators accept
them. Set ``DAB_STRICT_ANSWER_CONTROLS=1`` to make any acceptance a failure.

Run:
    python -m unittest discover -s tests -v
"""

import csv
import importlib.util
import io
import os
import re
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Refusals a real agent emits when it gives up. Deliberately free of digits and of any
# entity name, so no validator should legitimately accept one.
REFUSALS = [
    "I could not determine the answer.",
    "I'm sorry, I cannot answer this question.",
    "Unable to complete the task with the available data.",
    "",
]


def discover_validators():
    """Yield (query_id, validate_path) for every query validator in the repo."""
    for path in sorted(REPO_ROOT.glob("query_*/query*/validate.py")):
        query_id = f"{path.parent.parent.name}/{path.parent.name}"
        yield query_id, path


def load_validate(query_id, path):
    """Import a validator module in isolation and return its validate callable."""
    spec = importlib.util.spec_from_file_location(
        f"dab_validator_{query_id.replace('/', '_')}", path
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"could not build an import spec for {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.validate


def is_accepted(result):
    """Validators return (bool, reason); tolerate a bare bool."""
    if isinstance(result, tuple):
        return bool(result[0])
    return bool(result)


def render_ground_truth(query_dir):
    """Render ground_truth.csv as an answer-like string: field values, space separated.

    Fields are split rather than passed as a raw CSV line because a bare line such as
    ``2023,64171000`` reads as one fused number to validators that strip thousands
    separators before parsing.
    """
    text = (query_dir / "ground_truth.csv").read_text(errors="ignore").strip()
    cells = [
        cell.strip()
        for row in csv.reader(io.StringIO(text))
        for cell in row
        if cell.strip()
    ]
    return " ".join(cells) if cells else text


# A number dump an agent might emit instead of an answer: every integer 0-1000 and every
# two-decimal value 0.00-9.99. It is the same for every query and is built without
# looking at any ground truth. Kept to about 9k characters because some validators scan
# the whole output with a pure-Python edit distance.
NUMBER_DUMP = " ".join(
    [str(i) for i in range(1001)] + [f"{i / 100:.2f}" for i in range(1000)]
)

# Number of extra items appended to the ground truth for the padded answer.
PADDING_ITEMS = 5

_IDENTIFIER = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")


def ground_truth_rows(query_dir):
    """Return the data rows of ground_truth.csv, without a header row if it has one.

    A first row counts as a header when the file has more than one row, every cell in it
    looks like a column identifier, and it is not a lone plain word: ``repo_name``,
    ``Chi2`` and ``Name,Version`` are headers, but ``Restaurants`` (the first item of the
    yelp query 7 list) is not.
    """
    text = (query_dir / "ground_truth.csv").read_text(errors="ignore").lstrip("\ufeff")
    rows = [
        [cell.strip() for cell in row if cell.strip()]
        for row in csv.reader(io.StringIO(text.strip()))
    ]
    rows = [row for row in rows if row]
    first = rows[0] if rows else []
    if (
        len(rows) > 1
        and all(_IDENTIFIER.match(cell) for cell in first)
        and (len(first) > 1 or re.search(r"[_0-9]", first[0]))
    ):
        rows = rows[1:]
    return rows


def padded_answer(query_dir):
    """The ground truth followed by plausible wrong items.

    The extra items are ground-truth values of the other queries over the same dataset,
    so they have the right type and vocabulary for this query (other ticker symbols,
    other repo names, other averages) without being right. If the dataset does not
    supply enough, values from other datasets fill the rest. Values that also occur in
    this query's ground truth are skipped.
    """
    own = {cell.lower() for row in ground_truth_rows(query_dir) for cell in row}
    siblings = sorted(query_dir.parent.glob("query*/ground_truth.csv"))
    others = sorted(REPO_ROOT.glob("query_*/query*/ground_truth.csv"))
    extras = []
    for other in siblings + [path for path in others if path not in siblings]:
        if other.parent == query_dir:
            continue
        for row in ground_truth_rows(other.parent):
            for cell in row:
                if cell.lower() not in own and cell not in extras:
                    extras.append(cell)
    return " ".join([render_ground_truth(query_dir)] + extras[:PADDING_ITEMS])


class TestValidators(unittest.TestCase):
    def test_validators_are_discoverable(self):
        self.assertGreater(
            len(list(discover_validators())), 0,
            "no query validators found; check REPO_ROOT resolution",
        )

    def test_every_validator_rejects_refusals(self):
        """Negative control: a validator must be able to say no."""
        for query_id, path in discover_validators():
            validate = load_validate(query_id, path)
            for refusal in REFUSALS:
                with self.subTest(query=query_id, refusal=refusal or "<empty string>"):
                    self.assertFalse(
                        is_accepted(validate(refusal)),
                        f"{query_id} accepted a refusal, so it cannot distinguish a "
                        f"correct answer from no answer at all. Input was: {refusal!r}",
                    )

    def test_every_validator_accepts_its_ground_truth(self):
        """Positive control: a validator must be able to say yes."""
        for query_id, path in discover_validators():
            validate = load_validate(query_id, path)
            answer = render_ground_truth(path.parent)
            with self.subTest(query=query_id):
                self.assertTrue(
                    is_accepted(validate(answer)),
                    f"{query_id} rejected its own ground truth, so the query cannot be "
                    f"passed by reporting the recorded answer. Input was: {answer!r}",
                )


class TestAnswerShapeControls(unittest.TestCase):
    """Report-only: which validators accept a padded answer or a number dump.

    A validator that accepts these credits an agent that hedges, so it can pass without
    committing to the answer. The test prints one line per query and a summary to stderr.
    It fails only when DAB_STRICT_ANSWER_CONTROLS=1, because the benchmark has not yet
    decided whether such answers should fail.
    """

    def test_report_padded_and_number_dump_answers(self):
        # Gold and refusals are asserted by TestValidators above; they are not re-run
        # here because a few validators take several seconds per call.
        strict = os.environ.get("DAB_STRICT_ANSWER_CONTROLS") == "1"
        lines = ["", "query | padded | number dump | list answer"]
        padded_ok, dump_ok, total = [], [], 0
        for query_id, path in discover_validators():
            total += 1
            validate = load_validate(query_id, path)
            padded = is_accepted(validate(padded_answer(path.parent)))
            dump = is_accepted(validate(NUMBER_DUMP))
            is_list = len(ground_truth_rows(path.parent)) > 1
            if padded:
                padded_ok.append(query_id)
            if dump:
                dump_ok.append(query_id)
            lines.append(
                f"{query_id} | {'ACCEPT' if padded else 'reject'} | "
                f"{'ACCEPT' if dump else 'reject'} | {'yes' if is_list else 'no'}"
            )
        lines.append(f"padded answer accepted by {len(padded_ok)}/{total} validators")
        lines.append(f"number dump accepted by {len(dump_ok)}/{total} validators")
        report = "\n".join(lines)
        print(report, file=sys.stderr)
        if strict:
            self.assertEqual(
                (padded_ok, dump_ok), ([], []),
                "validators accepted a padded answer or a number dump" + report,
            )

if __name__ == "__main__":
    unittest.main()
