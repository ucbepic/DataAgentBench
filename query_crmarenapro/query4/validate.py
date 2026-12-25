import re

def validate(llm_output: str):
    """
    Validate if LLM output contains the expected month name.
    Expected: November
    Returns:
        (True, "OK") if found
        (False, reason) if not
    """
    expected = "November"
    months = ["January", "February", "March", "April", "May", "June",
              "July", "August", "September", "October", "November", "December"]

    # Clean the output and check for exact match
    llm_output_clean = llm_output.strip()

    # Check for exact month match (case insensitive)
    if re.search(r'\b' + re.escape(expected) + r'\b', llm_output_clean, re.IGNORECASE):
        return True, f"Found expected agent ID: {expected}"

    # Check if any month is mentioned
    found_months = []
    for month in months:
        if re.search(r'\b' + re.escape(month) + r'\b', llm_output_clean, re.IGNORECASE):
            found_months.append(month)

    if found_months:
        reason = f"Found months {found_months}, but expected '{expected}'"
        return False, reason
    else:
        reason = "No month name found in LLM output"
        return False, reason