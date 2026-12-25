import re


def validate(llm_output: str):
    expected = "NWCC"

    # Whole-word match, as the abbreviation loop below already does. Plain
    # containment accepted the gold glued inside a longer token.
    if re.search(r'\b' + re.escape(expected) + r'\b', llm_output, re.IGNORECASE):
        return True, f"Found expected GACC abbreviation: {expected}"

    gacc_abbrevs = ["AICC", "NRCC", "NWCC", "RMCC", "SACC", "SWCC", "ONCC", "OSCC", "EACC", "GBCC"]
    found = [a for a in gacc_abbrevs if re.search(r'\b' + a + r'\b', llm_output, re.IGNORECASE)]
    if found:
        return False, f"Found GACC abbreviations {found}, but expected '{expected}'"
    return False, "No GACC abbreviation found in LLM output"
