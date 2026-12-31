"""Validate a complete CSV answer against the independently computed key."""

import csv
import io
from pathlib import Path


def validate(llm_output: str):
    with Path(__file__).with_name("ground_truth.csv").open(encoding="utf-8", newline="") as key:
        header, *expected = csv.reader(key)
    try:
        rows = csv.reader(io.StringIO(llm_output.strip().removeprefix("\ufeff")), strict=True)
        if next(rows, None) != header:
            return False, "Missing or incorrect CSV header."
        actual = list(rows)
    except csv.Error:
        return False, "Malformed CSV."
    if sorted(actual) != sorted(expected):
        return False, "The submitted rows do not match the expected rows."
    return True, "Complete CSV matches the expected result."
