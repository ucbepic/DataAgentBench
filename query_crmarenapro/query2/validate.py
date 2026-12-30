import re

def validate(llm_output: str):
    """
    Validate if LLM output contains an accepted knowledge article ID.
    Accepted:
        ka0Wt000000Eq0MIAS (Volume-Based Discounts), the original golden,
            which holds when the article's dollar tiers are read as unit quantities
        ka0Wt000000Ens5IAC (Mandatory Bundles for Quotes), which the quote
            violates as written: it has PulseSim Pro without CircuitMaster
            Analyzer and VeriSim Express (see issue #119)
    Returns:
        (True, "OK") if found
        (False, reason) if not
    """
    accepted = ["ka0Wt000000Eq0MIAS", "ka0Wt000000Ens5IAC"]

    # Clean the output and check for exact match
    llm_output_clean = llm_output.strip()

    # Check for exact ID match (case sensitive for IDs)
    for expected in accepted:
        if expected in llm_output_clean:
            return True, f"Found expected agent ID: {expected}"

    # Check if any knowledge article ID pattern is present (starts with 'ka0')
    ka_pattern = r'ka0[A-Za-z0-9]{15}'
    found_ids = re.findall(ka_pattern, llm_output_clean)

    if found_ids:
        reason = f"Found knowledge article IDs {found_ids}, but expected one of {accepted}"
        return False, reason
    else:
        # Check for "None" or "No violation" responses
        if re.search(r'\b(none|no violation|no policy violation)\b', llm_output_clean, re.IGNORECASE):
            reason = "LLM output indicates no policy violation, but expected knowledge article ID"
            return False, reason
        else:
            reason = "No knowledge article ID found in LLM output"
            return False, reason
