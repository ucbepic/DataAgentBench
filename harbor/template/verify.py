"""Grade one DAB query inside a Harbor trial.

Harbor copies this folder to /tests after the agent finishes and runs test.sh.
It reads the agent's answer from /app/answer.txt and judges it with one of
two judges, both copied next to this file, chosen by harbor/run.py --judge
(DAB_JUDGE in the verifier's environment, which run.py passes to `harbor run`):

    llm (default)  the LLM judge ensemble, eval/eval.py, with the query's
                   question; DAB_ENSEMBLE chooses the models (default: the
                   default ensemble)
    non-llm        the query's original validate.py, with its ground truth

and writes:

    /logs/verifier/reward.json   {"reward": 1 or 0, "unsure": 1 or 0}
                                 an unsure verdict (llm only) scores 0 and sets unsure
    /logs/verifier/result.json   the verdict and the answer, plus each model's
                                 per-trial votes (llm) or the validator's reason
"""

import importlib.util
import json
import os
import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS_DIR))

ANSWER_PATH = Path("/app/answer.txt")
LOGS_DIR = Path("/logs/verifier")


def judge_llm(dataset: str, query: str, answer: str) -> dict:
    from eval.eval import ENSEMBLE, claude_auth, evaluate, parse_ensemble

    ensemble = os.environ.get("DAB_ENSEMBLE") or ENSEMBLE
    scored = evaluate([{"dataset": dataset, "query": query, "answer": answer}], ensemble)[0]
    judges = []
    for j in scored["judges"]:
        detail = "probability" if j["judge"] == "decision" else "reply"
        details = j["probabilities"] if j["judge"] == "decision" else j["replies"]
        trials = []
        for vote, d, error in zip(j["votes"], details, j["errors"]):
            trials.append({"vote": vote, "error": error} if error else {"vote": vote, detail: d})
        judges.append({"model": f"{j['judge']}/{j['model']}", "trials": trials})
    result = {"verdict": scored["verdict"], "judges": judges}
    if any(j == "generation" and m.startswith("claude-") for j, m, _ in parse_ensemble(ensemble)):
        result["claude_auth"] = claude_auth()  # subscription or api-key, from the verifier's environment
    return result


def judge_validator(answer: str) -> dict:
    spec = importlib.util.spec_from_file_location("validate", TESTS_DIR / "validate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        result = module.validate(answer)
        # Validators return (bool, reason); tolerate a bare bool.
        is_valid, reason = (bool(result[0]), str(result[1]) if len(result) > 1 else "") \
            if isinstance(result, tuple) else (bool(result), "")
    except Exception as e:
        is_valid, reason = False, f"validator raised {type(e).__name__}: {e}"
    return {"verdict": "correct" if is_valid else "incorrect", "reason": reason}


def main() -> None:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    dataset, query = (TESTS_DIR / "qid.txt").read_text().strip().split("/")
    # Drop trailing whitespace only, such as the newline `echo` adds.
    answer = ANSWER_PATH.read_text(encoding="utf-8", errors="replace").rstrip() if ANSWER_PATH.exists() else ""

    from eval.eval import cut_answer

    judged, limit = cut_answer(f"{dataset}/{query}", answer)
    if answer == "":  # no answer to judge
        result = {"verdict": "incorrect"}
    elif os.environ.get("DAB_JUDGE", "llm") == "non-llm":
        result = judge_validator(judged)
    else:
        result = judge_llm(dataset, query, judged)
    # The full answer, so that a re-evaluation (eval/eval.py) can cut it the same way.
    result = {"verdict": result.pop("verdict"), "answer": answer,
              **({"truncated_to": limit} if limit else {}), **result}

    verdict = result["verdict"]
    (LOGS_DIR / "reward.json").write_text(json.dumps(
        {"reward": 1 if verdict == "correct" else 0, "unsure": 1 if verdict == "unsure" else 0}))
    (LOGS_DIR / "result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print(f"verdict={verdict}")


if __name__ == "__main__":
    main()
