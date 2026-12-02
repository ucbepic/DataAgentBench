import re

def validate(llm_output: str):
    from pathlib import Path
    gt = Path(__file__).parent.joinpath("ground_truth.csv").read_text().strip().lower()
    # Whole-word match: plain containment also accepted the gold glued inside a
    # longer token.
    if re.search(r'\b' + re.escape(gt) + r'\b', llm_output, re.IGNORECASE):
        return True, f"matched {gt!r}"
    return False, f"expected {gt!r}"
