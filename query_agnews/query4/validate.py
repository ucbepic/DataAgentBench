import re

def validate(llm_output: str):
    gt = "Africa"
    # Whole-word match: plain containment also accepted the gold glued inside a
    # longer token, e.g. "Africana".
    if re.search(r'\b' + re.escape(gt) + r'\b', llm_output, re.IGNORECASE):
        return True, "Ground truth found in LLM output."
    else:
        reason = f"Ground truth '{gt}' not found in LLM output: {llm_output}"
        return False, reason

        