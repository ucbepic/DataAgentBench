"""Sanity checks that every query validator can both accept and reject.

Each query ships its own ``validate.py`` exposing ``validate(llm_output) -> (bool, str)``.
Nothing currently checks those validators, so a validator that accepted any input would
score every agent correct on its query, and one that rejected every input would score
every agent wrong. Neither would be noticed.

Three complementary checks:

* **Negative control.** Every validator must reject refusals that contain no answer and
  no digits. A validator that accepts one cannot tell a correct answer from no answer.
* **Positive control.** Every validator must accept its own ``ground_truth.csv``, rendered
  as an answer-like string. A validator that rejects its own ground truth makes its query
  unpassable, and it also stops the negative control from being satisfiable trivially by
  a validator that always returns False.
* **Boundary control.** Every validator must reject its own ground truth embedded inside a
  longer token, which is not the answer: ``zqAfricaqz`` is not ``Africa`` and ``12020`` is
  not ``2020``. This is the defect from #78 and #93 -- a fast path that tests plain
  containment accepts both. Unlike the two controls above it is scoped (see
  ``boundary_probe``), because no single mechanical probe is fair to a structured gold.

Together these bound the validator: it must be able to say yes, and it must be able to
say no. They do not check that it says yes and no in exactly the right places, which
would require labelled agent answers this repo does not ship.

Run:
    python -m unittest discover -s tests -v
"""

import csv
import importlib.util
import io
import re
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


# A gold made only of letters, spaces and ``.'-`` is a word or phrase; one made only of
# digits is a number. Those are the two cases where "the gold inside a longer token" has a
# single obvious spelling, so they are the only ones probed. A Salesforce ID, a CSV table
# or a multi-cell gold has no such spelling, and inventing one would make this check argue
# with validators rather than catch them.
WORD_GOLD = re.compile(r"^[A-Za-z][A-Za-z .'-]*$")
NUMERIC_GOLD = re.compile(r"^-?\d+(?:\.\d+)?$")

# Validators that still accept the boundary probe. Each needs a judgement this check
# cannot make, so they are recorded rather than silently skipped. The test asserts this
# set does not grow AND that every entry is still a real gap, so a fix that forgets to
# delete its line here is reported too.
KNOWN_UNANCHORED = {
    # Matches the gold anywhere in a 200-char window around another match; the window,
    # not the token boundary, is what this one is asserting.
    "query_civic_unstructured/query9",
    # Falls back to plain containment after its own regex patterns miss; whether the
    # fallback should exist at all is the open question.
    "query_cve/query4",
    # Gate is inverted (``not in`` over the first 200 chars), so anchoring changes which
    # answers are rejected, not just which are accepted.
    "query_stockindex/query2",
    # Bidirectional (``gt in last or last in gt``), which deliberately tolerates an
    # abbreviation of the gold; anchoring would drop that.
    "query_usaspending/query4",
}


def boundary_probe(query_dir):
    """Return the gold embedded in a longer token, or None if this gold is not probeable.

    ``None`` means "no fair probe exists", which is different from "the validator passed".
    """
    cells = [
        cell.strip()
        for row in csv.reader(io.StringIO((query_dir / "ground_truth.csv").read_text(errors="ignore").strip()))
        for cell in row
        if cell.strip()
    ] if (query_dir / "ground_truth.csv").exists() else []
    if len(cells) != 1:
        return None
    gold = cells[0]
    if WORD_GOLD.match(gold) and len(gold) >= 3:
        # Letters on both sides: a different word, and still a plausible thing to appear
        # in an answer that is about the right subject but does not answer the question.
        return f"zq{gold}qz"
    if NUMERIC_GOLD.match(gold):
        # Digits on both sides: a different number.
        return f"1{gold}7"
    return None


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

    def test_every_validator_rejects_its_ground_truth_inside_a_longer_token(self):
        """Boundary control: the gold glued into a longer token is not the answer."""
        probed = 0
        for query_id, path in discover_validators():
            probe = boundary_probe(path.parent)
            if probe is None or query_id in KNOWN_UNANCHORED:
                continue
            probed += 1
            validate = load_validate(query_id, path)
            with self.subTest(query=query_id):
                self.assertFalse(
                    is_accepted(validate(probe)),
                    f"{query_id} accepted {probe!r}, which is not its ground truth. Its "
                    f"check tests plain containment, so it also accepts any answer that "
                    f"merely contains the gold inside a longer word or number. Match the "
                    f"gold as a whole word, as query_krama/query2 does.",
                )
        self.assertGreater(probed, 0, "no gold was probeable; check the gold classifiers")

    def test_the_known_unanchored_list_has_no_stale_entries(self):
        """A fixed validator must be removed from KNOWN_UNANCHORED, not left in it.

        Without this, the list becomes a graveyard: a validator fixed later keeps its
        exemption forever and nothing says the exemption is doing no work.
        """
        by_id = dict(discover_validators())
        for query_id in sorted(KNOWN_UNANCHORED):
            with self.subTest(query=query_id):
                self.assertIn(query_id, by_id, f"{query_id} is listed but does not exist")
                probe = boundary_probe(by_id[query_id].parent)
                self.assertIsNotNone(
                    probe, f"{query_id} has no probeable gold, so it needs no exemption"
                )
                validate = load_validate(query_id, by_id[query_id])
                self.assertTrue(
                    is_accepted(validate(probe)),
                    f"{query_id} now rejects {probe!r}, so it is fixed. Delete it from "
                    f"KNOWN_UNANCHORED.",
                )


if __name__ == "__main__":
    unittest.main()
