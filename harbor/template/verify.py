"""Grade one DAB query inside a Harbor trial.

Harbor copies this folder to /tests after the agent finishes and runs test.sh.
It reads the agent's answer from /app/answer.txt, runs the query's unchanged
validate.py on it, and writes the reward (1 or 0) to /logs/verifier/reward.txt.

This mirrors common_scaffold/validate/validate.py, which run_agent.py uses:
an empty answer fails, otherwise the query's validate(llm_output) decides.
"""

import importlib.util
import json
import sys
import traceback
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
ANSWER_PATH = Path("/app/answer.txt")
LOGS_DIR = Path("/logs/verifier")

# validate.py files import the shared helper common_scaffold.validate.levenshtein,
# which the generator copies next to this file.
sys.path.insert(0, str(TESTS_DIR))


def run_validator(answer: str) -> tuple[bool, str]:
    spec = importlib.util.spec_from_file_location("validate", TESTS_DIR / "validate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result = module.validate(answer)
    # Validators return (bool, reason); tolerate a bare bool.
    if isinstance(result, tuple):
        return bool(result[0]), str(result[1]) if len(result) > 1 else ""
    return bool(result), ""


def main() -> None:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    if ANSWER_PATH.exists():
        # Drop trailing whitespace only, such as the newline `echo` adds.
        answer = ANSWER_PATH.read_text(encoding="utf-8", errors="replace").rstrip()
    else:
        answer = ""

    if answer == "":
        is_valid, reason = False, f"no answer: {ANSWER_PATH} is missing or empty"
    else:
        try:
            is_valid, reason = run_validator(answer)
        except Exception:
            is_valid, reason = False, "validator raised an error:\n" + traceback.format_exc()

    (LOGS_DIR / "reward.txt").write_text("1\n" if is_valid else "0\n")
    (LOGS_DIR / "result.json").write_text(
        json.dumps(
            {
                "is_valid": is_valid,
                "reason": reason,
                "llm_answer": answer,
                "ground_truth": (TESTS_DIR / "ground_truth.csv").read_text(errors="ignore").strip(),
            },
            indent=2,
        )
    )
    print(f"is_valid={is_valid} reason={reason}")


if __name__ == "__main__":
    main()
