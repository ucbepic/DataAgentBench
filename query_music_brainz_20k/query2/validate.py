import re

def validate(llm_output: str):
    gt = "Amazon Music"
    # Whole-word match, tolerating any run of whitespace inside the phrase.
    # The previous check stripped all whitespace and used containment, which also
    # accepted the phrase glued inside a longer token.
    pattern = r'\b' + r'\s+'.join(re.escape(w) for w in gt.split()) + r'\b'
    if re.search(pattern, llm_output, re.IGNORECASE):
        return True, "Ground truth found in LLM output."
    else:
        reason = f"Ground truth '{gt}' not found in LLM output: {llm_output}"
        return False, reason

        