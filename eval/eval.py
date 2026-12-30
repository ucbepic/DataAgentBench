"""Score agent answers: 1 if an answer is correct, 0 if it is wrong.

An ensemble of judge models scores each answer: each model judges it a set
number of times (trials). If more than half of all the ensemble's trials
vote 1, the answer is correct (score 1); if more than half vote 0, it is
incorrect (score 0); otherwise it is unsure (score None), for a person to
review. 

A judge is either a decision model (Jev or OpenAI's) or a generation
model (any chat model: claude-* at Anthropic, gpt-* at OpenAI, anything
else at OpenRouter).


Usage:
    python -m eval.eval harbor/jobs/<job> --ensemble decision/gpt-6-luna:2,generation/claude-sonnet-5-5:2
    python -m eval.eval harbor/jobs/<job>/<trial>
    (the default ensemble)

Claude judge models use your Claude Code subscription (CLAUDE_CODE_OAUTH_TOKEN,
or your Claude Code sign-in) unless only ANTHROPIC_API_KEY is set, which pays
with API credit instead; see claude_auth().
"""

import argparse
import datetime
import json
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
import random
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from eval.templates import fill

# Shared, and the decision judges.
REPO = Path(__file__).resolve().parent.parent
CRITERIA = json.loads((Path(__file__).parent / "criteria.json").read_bytes())
MODEL = "typesafe/jev-1.13"  # Jev, a decision model
# Default ensemble: judge/model:trials, comma-separated. With 4 trials, an
# answer needs at least 3 votes either way; a 2-2 split is unsure.
ENSEMBLE = "decision/gpt-6-luna:2,generation/claude-sonnet-5-5:2"
JEV_URL = "https://openrouter.ai/api/v1/decisions"
OPENAI_DECISIONS_URL = "https://api.openai.com/v1/decisions"
OPENAI_DECISION_MODELS = ("gpt-6-luna",)
# Generation judges: chat models behind OpenAI-compatible endpoints, picked
# by model id. For claude-* models on the subscription (see claude_auth), the
# same prompt goes to the same model through the local Claude Code CLI
# (`claude -p`), since a subscription cannot call the API directly.
ANTHROPIC_URL = "https://api.anthropic.com/v1"
OPENAI_URL = "https://api.openai.com/v1"
OPENROUTER_URL = "https://openrouter.ai/api/v1"
CLAUDE_CODE = "claude -p"
CLAUDE_SYSTEM_PROMPT = "You grade answers. Follow the user's instructions exactly."
QUESTION_ID = "correct"
THRESHOLD = 0.7  # a Jev trial says yes only when P(yes) > THRESHOLD (TypeSafe suggests 0.7)
WORKERS = 10  # parallel calls per judge model; all models run at once
ANSWER_WINDOW = 200  # characters of an answer judged beyond its ground truth's length (see cut_answer)

_rate_limited = 0  # HTTP 429 replies seen, reported after a batch run
_rate_lock = threading.Lock()


def _note_http_error(code):
    global _rate_limited
    if code == 429:
        with _rate_lock:
            _rate_limited += 1


def load_case(qid):
    """Return (question, criteria entry) for 'dataset/n'.

    The correct answer is not sent separately: the criteria in the entry
    already state it in full.
    """
    dataset, n = qid.split("/")
    qdir = REPO / f"query_{dataset}" / f"query{n}"
    question = json.loads((qdir / "query.json").read_bytes())
    return question, CRITERIA[qid]


def cut_answer(qid, answer):
    """Return (the answer's first characters, the limit if it cut, else None).

    Both judges (this LLM ensemble and the non-LLM validate.py) see only the
    cut answer. The limit stops an agent from padding its answer with many
    candidates, or dumping numbers, so that one of them matches.
    """
    dataset, n = qid.split("/")
    ground_truth = REPO / f"query_{dataset}" / f"query{n}" / "ground_truth.csv"
    limit = len(ground_truth.read_text(encoding="utf-8-sig", errors="replace").strip()) + ANSWER_WINDOW
    return (answer[:limit], limit) if len(answer) > limit else (answer, None)


def build_request(qid, agent_answer, judge="decision", model=MODEL):
    """Return the request body that `judge` sends to `model` for qid.

    All three layouts carry the same text: the question, the agent answer,
    and the instructions and true/false criteria filled in from templates.py.
      decision, Jev (typesafe/*): one noul question with true/false criteria.
      decision, OpenAI (gpt-6-luna): one choice question between "1" and
          "0", described by the true and false criteria.
      generation: one chat message, ending with REPLY_RULE.
    """
    question, entry = load_case(qid)
    q = fill(entry["group"], entry["holes"])
    state = {"question": question, "agent_answer": agent_answer}

    if judge == "generation":
        text = "\n\n".join([
            "Instructions:\n" + q["instructions"],
            "Question:\n" + question,
            "Agent_answer:\n" + agent_answer,
            "Criteria:",
            "Correct answer:\n" + q["true"],
            "Wrong answer:\n" + q["false"],
            "Return only a single digit: 1 if the answer is correct, or 0 otherwise.",
        ])
        return {"model": model, "messages": [{"role": "user", "content": text}]}

    if judge != "decision":
        raise ValueError(f"unknown judge {judge!r}: use decision or generation")

    if model.startswith("typesafe/"):
        return {
            "model": model,
            "state": state,
            "questions": {
                QUESTION_ID: {
                    "type": "noul",
                    "instructions": q["instructions"],
                    "criteria": {"true": q["true"], "false": q["false"]},
                }
            },
        }

    if model in OPENAI_DECISION_MODELS:
        question_spec = {"type": "choice", "name": QUESTION_ID, "instructions": q["instructions"],
                         "choices": [{"value": "1", "description": q["true"]},
                                     {"value": "0", "description": q["false"]}]}
        # Predicate mode: every group but "empty" used it before. It refused many
        # correct answers, such as a bare "141" where the ground truth is 141.
        # question_spec = {"type": "predicate", "name": QUESTION_ID,
        #                  "instructions": q["instructions"] + "\n\nThe statement to judge: " + q["true"]}
        return {
            "model": model,
            "input": [{"role": "user", "content": [{"type": "input_json", "data": state}]}],
            "questions": [question_spec],
        }

    raise ValueError(f"unknown decision model {model!r}: use typesafe/jev-* or one of {OPENAI_DECISION_MODELS}")


class UnclearReply(ValueError):
    """A generation model replied with something other than 1 or 0; worth asking again."""


def parse_response(response, judge="decision", model=MODEL):
    """Return (vote, detail) from one response of `judge`'s `model`.

    The vote is 1 (correct) or 0 (wrong). The detail is P(yes) for a decision
    model and the reply text for a generation model.
      decision, Jev (typesafe/*): {"answers": {"correct": {"type": "noul",
          "noul": P(yes)}}}; the vote is yes when P(yes) is above THRESHOLD.
      decision, OpenAI (gpt-6-luna): {"answers": [{"type": "choice",
          "name": "correct", "probabilities": [{"value": "1", "probability":
          P(yes)}, ...]}]}; the vote is the more likely choice.
      generation: the reply text must be 1 or 0 (small decoration such as
          "0." or "**1**" is ignored). If it is not, its first and last
          non-empty lines are checked; a bare 1 or 0 there is the vote, unless
          the two lines give different digits. Otherwise UnclearReply is raised.
    Anything unexpected, including a refusal, raises an error, so it is never
    scored 0.
    """
    if judge == "generation":
        reply = response["choices"][0]["message"]["content"] or ""
        def digit(text):
            word = text.strip().strip(".\"'`*").strip()
            return int(word) if word in ("1", "0") else None
        vote = digit(reply)
        if vote is None:  # fallback: a bare digit on the first or last line
            lines = [ln for ln in reply.splitlines() if ln.strip()]
            found = {d for d in (digit(lines[0]), digit(lines[-1])) if d is not None} if lines else set()
            if len(found) != 1:
                raise UnclearReply(f"expected 1 or 0, got: {reply[:200]!r}")
            vote = found.pop()
        return vote, reply

    if judge != "decision":
        raise ValueError(f"unknown judge {judge!r}: use decision or generation")

    if model.startswith("typesafe/"):
        answer = response.get("answers", {}).get(QUESTION_ID)
        if not isinstance(answer, dict) or answer.get("type") != "noul":
            raise ValueError(f"expected a noul answer, got: {json.dumps(answer)[:500]}")
        p = float(answer["noul"])
        return int(p > THRESHOLD), p

    if model in OPENAI_DECISION_MODELS:
        for answer in response.get("answers", []):
            if answer.get("name") != QUESTION_ID:
                continue
            if answer.get("type") == "refusal":
                raise RuntimeError(f"the decision model refused: {json.dumps(answer)[:500]}")
            # if answer.get("type") == "predicate":  # predicate mode (see build_request)
            #     p = float(answer["probability"])
            #     return int(p > THRESHOLD), p
            if answer.get("type") != "choice":
                raise ValueError(f"expected a choice answer, got: {json.dumps(answer)[:500]}")
            p = {c["value"]: float(c["probability"]) for c in answer.get("probabilities", [])}.get("1")
            if p is None:
                raise ValueError(f"no probability for choice 1: {json.dumps(answer)[:500]}")
            return int(p > 0.5), p
        raise ValueError(f"cannot find answer '{QUESTION_ID}' in response: {json.dumps(response)[:500]}")

    raise ValueError(f"unknown decision model {model!r}: use typesafe/jev-* or one of {OPENAI_DECISION_MODELS}")


def parse_ensemble(spec):
    """Turn "judge/model:trials,..." into [(judge, model, trials), ...].

    The model may itself contain "/" or ":" (OpenRouter ids do); the trials
    are the number after the last ":".
    """
    members = []
    for part in spec.split(","):
        part = part.strip()
        judge, slash, rest = part.partition("/")
        model, colon, trials = rest.rpartition(":")
        if not (slash and colon and model and trials.isdigit() and int(trials) >= 1):
            raise ValueError(f"bad ensemble member {part!r}: use judge/model:trials, e.g. decision/gpt-6-luna:3")
        members.append((judge, model, int(trials)))
    return members


def claude_auth(env=None):
    """How claude-* judge models are paid, decided by the environment.

    "subscription" (`claude -p`) when CLAUDE_CODE_OAUTH_TOKEN is set, or when
    neither it nor ANTHROPIC_API_KEY is (then Claude Code's own sign-in is
    used); "api-key" (Anthropic's API) when only ANTHROPIC_API_KEY is set.
    """
    env = os.environ if env is None else env
    if env.get("ANTHROPIC_API_KEY") and not env.get("CLAUDE_CODE_OAUTH_TOKEN"):
        return "api-key"
    return "subscription"


def endpoint(judge, model):
    """Return (url, key variable) for one judge model.

      decision, Jev (typesafe/*):     OpenRouter's Decisions API, OPENROUTER_API_KEY
      decision, OpenAI (gpt-6-luna):  OpenAI's Decisions API, OPENAI_API_KEY
      generation, claude-*:           on the subscription, the local
                                      `claude -p` (url CLAUDE_CODE, no key);
                                      otherwise Anthropic, ANTHROPIC_API_KEY
                                      (see claude_auth)
      generation, gpt-*:              OpenAI, OPENAI_API_KEY
      generation, anything else:      OpenRouter, OPENROUTER_API_KEY
    Raises ValueError on an unknown judge or decision model.
    """
    if judge == "decision":
        if model.startswith("typesafe/"):
            return JEV_URL, "OPENROUTER_API_KEY"
        if model in OPENAI_DECISION_MODELS:
            return OPENAI_DECISIONS_URL, "OPENAI_API_KEY"
        raise ValueError(f"unknown decision model {model!r}: use typesafe/jev-* or one of {OPENAI_DECISION_MODELS}")
    if judge == "generation":
        if model.startswith("claude-"):
            if claude_auth() == "subscription":
                return CLAUDE_CODE, None
            return ANTHROPIC_URL + "/chat/completions", "ANTHROPIC_API_KEY"
        if model.startswith("gpt-"):
            return OPENAI_URL + "/chat/completions", "OPENAI_API_KEY"
        return OPENROUTER_URL + "/chat/completions", "OPENROUTER_API_KEY"
    raise ValueError(f"unknown judge {judge!r}: use decision or generation")


def make_trial(judge, model, temperature=None, retries=5):
    """Return trial(qid, agent_answer) -> (vote, detail, error) for one judge model.

    The detail is P(yes) for a decision model and the reply for a generation
    model. A trial that fails returns (None, None, error) instead of raising.
    Each call retries on network errors, HTTP 429/5xx, and (for generation) a
    reply that is not 1 or 0, before its trial counts as failed. A bad judge,
    model, or missing key raises at once, before any call.
    """
    url, key_env = endpoint(judge, model)
    if url == CLAUDE_CODE and temperature is not None:
        raise ValueError("the Claude Code subscription does not take a temperature")
    api_key = os.environ.get(key_env) if key_env else None
    if key_env and not api_key:
        raise RuntimeError(f"{key_env} is not set (needed by {judge}/{model})")
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    timeout = 60 if judge == "decision" else 120

    def send(request):
        """One request; return the parsed (vote, detail)."""
        if url != CLAUDE_CODE:
            req = urllib.request.Request(url, data=json.dumps(request).encode(), headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return parse_response(json.loads(resp.read()), judge, model)
        # Claude Code subscription: one reply, no tools, no project files.
        cmd = ["claude", "-p", "--model", model, "--output-format", "json",
               "--tools", "", "--strict-mcp-config", "--disable-slash-commands",
               "--no-session-persistence", "--system-prompt", CLAUDE_SYSTEM_PROMPT]
        # An API key in the environment would take precedence over the
        # subscription sign-in, so hide it.
        env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
        with tempfile.TemporaryDirectory() as empty:
            run = subprocess.run(cmd, input=request["messages"][0]["content"], cwd=empty, env=env,
                                 capture_output=True, text=True, timeout=timeout)
        out = json.loads(run.stdout) if run.stdout.strip().startswith("{") else {}
        if run.returncode != 0 or out.get("is_error") or "result" not in out:
            detail = out.get("result") or out.get("errors") or run.stderr or run.stdout
            raise RuntimeError(f"claude -p failed (exit {run.returncode}): {str(detail)[:500]!r}")
        return parse_response({"choices": [{"message": {"content": out["result"]}}]}, judge, model)

    def call_once(request):
        unclear = None
        for attempt in range(retries):
            delay = 2 ** attempt
            try:
                return send(request)
            except UnclearReply as e:
                unclear = e
            except urllib.error.HTTPError as e:
                _note_http_error(e.code)
                if e.code not in (429, 500, 502, 503, 504) or attempt == retries - 1:
                    raise RuntimeError(f"{model} HTTP {e.code}: {e.read()[:500]!r}") from e
                retry_after = e.headers.get("Retry-After") if e.headers else None
                if retry_after is not None:
                    try:
                        val = float(retry_after)
                    except ValueError:
                        val = -1.0
                    if val >= 0:
                        delay = min(val, 60.0)
                e.close()
            except (urllib.error.URLError, TimeoutError, subprocess.TimeoutExpired):
                if attempt == retries - 1:
                    raise
            if attempt < retries - 1:
                time.sleep(delay + random.uniform(0, 1))
        raise RuntimeError(f"no 1/0 reply after {retries} tries; last: {unclear}")

    def trial(qid, agent_answer):
        try:
            request = build_request(qid, agent_answer, judge, model)
            if judge == "generation" and temperature is not None:
                request["temperature"] = temperature
            vote, detail = call_once(request)
            return vote, detail, None
        except Exception as e:
            return None, None, f"{type(e).__name__}: {e}"

    return trial


def evaluate(records, ensemble=ENSEMBLE, workers=WORKERS, temperature=None, on_scored=None):
    """Score answers with an ensemble of judge models.

    records: dicts with "dataset", "query", and "answer" (any other keys, such
    as "run", are kept). ensemble: "judge/model:trials,..." (see
    parse_ensemble). Each judge model has its own pool of `workers` calls,
    and all the models run at once, so up to `workers` x models calls are in
    flight. on_scored(done, total) is called when an answer has all its votes.

    Returns the records in input order, each with:
      verdict: "correct" if more than half of all the ensemble's trials vote
               1, "incorrect" if more than half vote 0, and "unsure"
               otherwise (a split, or too many failed trials), for a person
               to review
      score:   1, 0, or None, to match the verdict
      votes:   every trial's vote, model by model (None for a failed trial)
      judges:  one entry per model: judge, model, votes, errors, and
               probabilities (decision) or replies (generation)
    """
    members = parse_ensemble(ensemble)
    non_empty = [bool((rec["answer"] or "").strip()) for rec in records]
    if not any(non_empty):
        return [{**rec, "verdict": "incorrect", "score": 0, "votes": [], "judges": []} for rec in records]
    trials = [make_trial(judge, model, temperature) for judge, model, _ in members]
    pools = [ThreadPoolExecutor(max_workers=workers) for _ in members]
    try:
        # Queue every call first, so all the models' pools work at once.
        futures = [
            [[pool.submit(trial, f"{r['dataset']}/{r['query']}", r["answer"]) for _ in range(n)]
             if ok else None
             for r, ok in zip(records, non_empty)]
            for pool, trial, (_, _, n) in zip(pools, trials, members)
        ]
        answer_of = {f: i for per_record in futures for i, calls in enumerate(per_record) for f in calls or ()}
        left = Counter(answer_of.values())  # each answer's calls still to come
        for f in as_completed(answer_of):
            left[answer_of[f]] -= 1
            if on_scored and not left[answer_of[f]]:
                on_scored(len(records) - sum(1 for n in left.values() if n), len(records))
        scored = []
        for i, rec in enumerate(records):
            if not non_empty[i]:
                scored.append({**rec, "verdict": "incorrect", "score": 0, "votes": [], "judges": []})
                continue
            votes, judges = [], []
            for (judge, model, _), per_record in zip(members, futures):
                results = [f.result() for f in per_record[i]]
                model_votes = [v for v, _, _ in results]
                votes += model_votes
                details = "probabilities" if judge == "decision" else "replies"
                judges.append({"judge": judge, "model": model, "votes": model_votes,
                               details: [d for _, d, _ in results], "errors": [e for _, _, e in results]})
            yes, no = votes.count(1), votes.count(0)
            verdict = ("correct" if yes * 2 > len(votes) else
                       "incorrect" if no * 2 > len(votes) else "unsure")
            score = {"correct": 1, "incorrect": 0, "unsure": None}[verdict]
            scored.append({**rec, "verdict": verdict, "score": score, "votes": votes, "judges": judges})
        return scored
    finally:
        for pool in pools:
            pool.shutdown(cancel_futures=True)


def verifier_judges(judges):
    """A scored answer's judges (from evaluate) in the form Harbor's verifier
    saves them in verifier/result.json: each model's per-trial votes."""
    out = []
    for j in judges:
        detail = "probability" if j["judge"] == "decision" else "reply"
        details = j["probabilities"] if j["judge"] == "decision" else j["replies"]
        trials = [{"vote": vote, "error": error} if error else {"vote": vote, detail: d}
                  for vote, d, error in zip(j["votes"], details, j["errors"])]
        out.append({"model": f"{j['judge']}/{j['model']}", "trials": trials})
    return out


def load_answers(path):
    """Records from a Harbor job folder or one of its trial folders.

    Each trial's answer is the one harbor/template/verify.py saved in its
    verifier/result.json. Returns (records, skipped): skipped counts trials
    with no saved answer (the trial failed, or it ran before answers were saved).
    Raises ValueError if path is neither a job folder nor a trial folder.
    """
    path = Path(path)
    if (path / "verifier").is_dir() or (path / "agent").is_dir():  # a trial folder
        trials = [path]
    elif path.is_dir():
        trials = sorted(p for p in path.iterdir() if (p / "result.json").exists())
    else:
        raise ValueError(f"{path} is not a Harbor job or trial folder")
    if not trials:
        raise ValueError(f"{path} has no trials")
    spelling = {d.name.removeprefix("query_").lower(): d.name.removeprefix("query_")
                for d in REPO.glob("query_*")}
    records, skipped = [], 0
    for trial in trials:
        saved = trial / "verifier" / "result.json"
        answer = json.loads(saved.read_bytes()).get("answer") if saved.exists() else None
        if answer is None or not (trial / "result.json").exists():
            skipped += 1
            continue
        task, _, query = json.loads((trial / "result.json").read_bytes())["task_name"].rpartition("-query")
        records.append({"dataset": spelling.get(task, task), "query": query,
                        "run": trial.name.rpartition("__")[2], "answer": answer})
    return records, skipped


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", type=Path, help="a Harbor job folder (harbor/jobs/<job>) or one of its trial folders")
    ap.add_argument("--ensemble", default=ENSEMBLE,
                    help=f"judge/model:trials, comma-separated (default {ENSEMBLE})")
    ap.add_argument("--workers", type=int, default=WORKERS,
                    help=f"parallel calls per judge model; all models run at once (default {WORKERS})")
    ap.add_argument("--dry-run", action="store_true", help="print each judge model's request for each answer and exit")
    ap.add_argument("--temperature", type=float, help="for generation models (default: the endpoint's own)")
    args = ap.parse_args()
    if args.workers < 1:
        ap.error("--workers must be at least 1")
    # Check the ensemble and the input before any call.
    try:
        members = parse_ensemble(args.ensemble)
        urls = [endpoint(judge, model) for judge, model, _ in members]
        records, skipped = load_answers(args.path)
    except ValueError as e:
        ap.error(str(e))
    if skipped:
        print(f"skipped {skipped} trial(s) with no saved answer", file=sys.stderr)
    unknown = sorted({f"{r['dataset']}/{r['query']}" for r in records} - set(CRITERIA))
    if unknown:
        sys.exit(f"no criteria for: {', '.join(unknown)}")

    # Judge each answer's first characters only, as Harbor's verifier does.
    cuts = [cut_answer(f"{r['dataset']}/{r['query']}", r["answer"]) for r in records]
    judged = [{**r, "answer": answer} for r, (answer, _) in zip(records, cuts)]

    if args.dry_run:
        for r in judged:
            qid = f"{r['dataset']}/{r['query']}"
            for (judge, model, trials), (url, key_env) in zip(members, urls):
                request = build_request(qid, r["answer"], judge, model)
                print(f"=== {qid} run {r['run']}: {judge}/{model}, {trials} trials -> {url} "
                      f"({key_env or 'Claude Code sign-in'})")
                if judge == "decision":
                    print(json.dumps(request, indent=2, ensure_ascii=False))
                else:
                    print(request["messages"][0]["content"])
        return

    started = datetime.datetime.now()
    start = time.time()
    try:
        scored = evaluate(judged, args.ensemble, args.workers, args.temperature)
    except (ValueError, RuntimeError) as e:  # a bad setup, such as a missing key
        sys.exit(str(e))
    for r, original, (_, limit) in zip(scored, records, cuts):
        r["answer"] = original["answer"]  # the full answer, as in the trial's result.json
        if limit:
            r["truncated_to"] = limit
    output = args.path / f"scores_{started:%Y-%m-%d__%H-%M-%S}.json"
    run_args = {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items() if k != "dry_run"}
    if any(judge == "generation" and model.startswith("claude-") for judge, model, _ in members):
        run_args["claude_auth"] = claude_auth()  # chosen from the environment, not an argument
    output.write_text(json.dumps({"args": run_args, "answers": scored}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    count = {v: sum(r["verdict"] == v for r in scored) for v in ("correct", "incorrect", "unsure")}
    trial_errors = sum(e is not None for r in scored for j in r["judges"] for e in j["errors"])
    print(f"{len(scored)} answers: {count['correct']} correct, {count['incorrect']} incorrect, "
          f"{count['unsure']} unsure (for a person to review), "
          f"{trial_errors} failed trials, {_rate_limited} HTTP 429 replies, "
          f"{time.time() - start:.0f}s with {args.workers} workers per model; scores in {output}",
          file=sys.stderr)


if __name__ == "__main__":
    main()
