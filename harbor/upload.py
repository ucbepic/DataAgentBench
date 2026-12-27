"""Upload a DataAgentBench (DAB) job to the Harbor Hub, optionally with your
re-evaluations in place of the original verdicts.

Without --scores this is `harbor upload <job>`. With --scores, each answer in
the given scores files (written by `python -m eval.eval`, see DOCUMENTATION.md,
Re-Evaluation without Rerunning the Agent) replaces its trial's original
verdict in what is uploaded: the trial's verifier/result.json and
verifier/reward.json, its reward in result.json, and the job's reward totals.
Your job folder is not changed: the upload is made from a copy, which is
deleted afterwards. The copy shares the unchanged files with your job folder
(hard links), so it takes almost no disk space.

If an answer is in more than one scores file, the latest re-evaluation wins:
the file with the latest time in its name (scores_<time>.json). Each answer
must be one of the job's trials, with the same answer text.

The job is always uploaded as public (`harbor upload --public`), as the
leaderboard needs: anyone can then view it on the Hub. Other options after --
go to `harbor upload` unchanged, such as --share-org. See `harbor upload --help`.

After the upload, it prints the job's Hub link and the command that submits
it to the leaderboard (harbor/submit/cli.py).

Examples (run from the repo root):
    python harbor/upload.py harbor/jobs/<job>
    python harbor/upload.py harbor/jobs/<job> \\
        --scores harbor/jobs/<job>/scores_<time>.json
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from eval.eval import verifier_judges  # noqa: E402


def read(path: Path) -> dict:
    return json.loads(path.read_text())


def write(path: Path, data: dict, indent: int | None = 2) -> None:
    """Replace a file in the copy without touching the job folder's file,
    which it may share through a hard link."""
    path.unlink(missing_ok=True)
    path.write_text(json.dumps(data, indent=indent, ensure_ascii=False))


def link_or_copy(src: str, dst: str) -> None:
    try:
        os.link(src, dst)
    except OSError:  # e.g. another disk
        shutil.copy2(src, dst)


def job_trials(job: Path) -> dict[tuple[str, str], Path]:
    """{(task name, run id): trial folder}; the run id is the trial folder's
    suffix, as eval/eval.py records it."""
    trials = {}
    for trial in job.iterdir():
        if (trial / "result.json").exists():
            trials[(read(trial / "result.json")["task_name"], trial.name.rpartition("__")[2])] = trial
    return trials


def scores_time(scores_file: Path) -> datetime.datetime:
    """When a scores file was made, from its name: scores_<time>.json."""
    try:
        return datetime.datetime.strptime(scores_file.stem.removeprefix("scores_"), "%Y-%m-%d__%H-%M-%S")
    except ValueError:
        raise ValueError(f"{scores_file}: not named scores_<time>.json, as eval/eval.py names it") from None


def new_verdicts(job: Path, scores_files: list[Path]) -> dict[str, dict]:
    """{trial folder name: verifier/result.json content}, from the scores files;
    for an answer in several files, the one from the latest file."""
    times = {f: scores_time(f) for f in dict.fromkeys(f.resolve() for f in scores_files)}
    if len(set(times.values())) < len(times):
        raise ValueError("two scores files have the same time; pass only one of them")
    trials = job_trials(job)
    out = {}
    for scores_file in sorted(times, key=times.get):  # later files overwrite earlier ones
        scores = read(scores_file)
        claude_auth = scores.get("args", {}).get("claude_auth")
        for r in scores["answers"]:
            key = (f"{r['dataset'].lower()}-query{r['query']}", r["run"])
            trial = trials.get(key)
            if trial is None:
                raise ValueError(f"{scores_file}: {key[0]} run {key[1]} is not a trial of {job}")
            saved = trial / "verifier" / "result.json"
            if not saved.exists() or read(saved).get("answer") != r["answer"]:
                raise ValueError(f"{scores_file}: the answer of {trial.name} differs from its trial's")
            # The same form as harbor/template/verify.py writes.
            out[trial.name] = {
                "verdict": r["verdict"], "answer": r["answer"],
                **({"truncated_to": r["truncated_to"]} if r.get("truncated_to") else {}),
                "judges": verifier_judges(r["judges"]),
                **({"claude_auth": claude_auth} if claude_auth else {}),
                "re_evaluation": scores_file.name,
            }
    return out


def apply_verdicts(job: Path, verdicts: dict[str, dict]) -> None:
    """Write the new verdicts into the copied job and redo its reward totals."""
    for name, result in verdicts.items():
        trial = job / name
        rewards = {"reward": 1 if result["verdict"] == "correct" else 0,
                   "unsure": 1 if result["verdict"] == "unsure" else 0}
        write(trial / "verifier" / "result.json", result)
        write(trial / "verifier" / "reward.json", rewards, indent=None)
        trial_result = read(trial / "result.json")
        trial_result["verifier_result"] = {**(trial_result.get("verifier_result") or {}), "rewards": rewards}
        write(trial / "result.json", trial_result, indent=4)

    # The job's per-eval reward totals, as Harbor computes them (JobStats and
    # the default Mean metric, where a trial with no rewards counts as 0).
    job_result = read(job / "result.json")
    evals = job_result.get("stats", {}).get("evals", {})
    groups: dict[str, list[dict | None]] = {}
    reward_stats: dict[str, dict] = {}
    for trial in sorted(job.iterdir()):
        if not (trial / "result.json").exists():
            continue
        r = read(trial / "result.json")
        model = ((r.get("agent_info") or {}).get("model_info") or {}).get("name")
        key = "__".join(x for x in (r["agent_info"]["name"], model, r.get("source") or "adhoc") if x)
        rewards = (r.get("verifier_result") or {}).get("rewards")
        groups.setdefault(key, []).append(rewards)
        for k, v in (rewards or {}).items():
            reward_stats.setdefault(key, {}).setdefault(k, {}).setdefault(str(v), []).append(r["trial_name"])
    for key, stats in evals.items():
        if key not in groups:
            continue
        stats["reward_stats"] = reward_stats.get(key, {})
        rewards = groups[key]
        keys = sorted({k for r in rewards if r for k in r})
        if len(stats.get("metrics") or []) == 1 and len(keys) > 1:
            stats["metrics"] = [{k: sum((r or {}).get(k, 0) for r in rewards) / len(rewards) for k in keys}]
    write(job / "result.json", job_result, indent=1)


def copy_job(job: Path, into: Path) -> Path:
    """A copy of the job folder with the same name (Harbor archives the job
    under its folder name), sharing its files through hard links."""
    copy = into / job.name
    shutil.copytree(job, copy, copy_function=link_or_copy, symlinks=True)
    return copy


HUB_URL = "https://hub.harborframework.com"


def uploaded(job: Path, returncode: int) -> int:
    """After `harbor upload`: print the job's Hub link and how to submit it."""
    if returncode == 0:
        link = f"{HUB_URL}/jobs/{read(job / 'result.json')['id']}"
        print(f"\nuploaded: {link}\nto submit it to the leaderboard, run:\n"
              f"  python harbor/submit/cli.py submit {link}")
    return returncode


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    harbor_extra: list[str] = []
    if "--" in argv:
        split = argv.index("--")
        argv, harbor_extra = argv[:split], argv[split + 1:]
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("job", type=Path, help="a Harbor job folder, e.g. harbor/jobs/<job>")
    parser.add_argument("--scores", type=Path, nargs="+", default=[], metavar="SCORES_FILE",
                        help="scores files from `python -m eval.eval` whose verdicts to upload")
    parser.add_argument("--dry-run", action="store_true",
                        help="prepare the upload, print the command and keep the copy, without uploading")
    args = parser.parse_args(argv)
    if "--private" in harbor_extra:
        parser.error("DAB jobs are uploaded as public, for the leaderboard; --private is not allowed")
    if "--public" not in harbor_extra:
        harbor_extra.append("--public")

    job = args.job.resolve()
    if not (job / "result.json").exists() or not (job / "config.json").exists():
        parser.error(f"{args.job} is not a Harbor job folder")
    if not args.dry_run and shutil.which("harbor") is None:
        print("harbor is not installed or not on PATH", file=sys.stderr)
        return 1
    if not args.scores:
        command = ["harbor", "upload", str(job), *harbor_extra]
        print("running:", " ".join(command))
        return 0 if args.dry_run else uploaded(job, subprocess.run(command).returncode)

    try:
        verdicts = new_verdicts(job, args.scores)
    except (ValueError, KeyError, json.JSONDecodeError) as e:
        parser.error(str(e))
    # Next to the job folder, so that hard links work (same disk).
    tmp = Path(tempfile.mkdtemp(prefix=".upload-", dir=job.parent))
    try:
        copy = copy_job(job, tmp)
        apply_verdicts(copy, verdicts)
        changed = sum(read(job / n / "verifier" / "result.json")["verdict"] != v["verdict"]
                      for n, v in verdicts.items())
        print(f"uploading {len(verdicts)} re-evaluated verdict(s) ({changed} changed) from {len({f.resolve() for f in args.scores})} scores file(s)")
        command = ["harbor", "upload", str(copy), *harbor_extra]
        print("running:", " ".join(command))
        if args.dry_run:
            print(f"kept the prepared copy: {copy}")
            return 0
        return uploaded(job, subprocess.run(command).returncode)
    finally:
        if not args.dry_run:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
