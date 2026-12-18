"""Compute the Harbor digest of every DAB task at a commit of DAB's main branch.

When a job starts, Harbor records each task's digest (lock.json) from the
task's files, and harbor/run.py records the DAB commit it ran from (DAB_COMMIT
in the job's verifier environment). A trial ran an unchanged task only if its
digest equals the digest this script computes for its task at that commit.

DAB is not published on the Harbor registry, which would otherwise hold the
digests, so this script makes them: it takes the commit's files from git
(without the large data files), generates every task (each query in each of
the four prompt modes) with that commit's harbor/adapter.py, as run.py does,
and computes the digest with Harbor's formula:

    files   = task.toml, instruction.md, README.md, and every file under
              environment/, tests/, solution/ and steps/, sorted by path
    digest  = "sha256:" + SHA256( for each file: path + "\\0" + SHA256(file) + "\\n" )

Large data files take their SHA256 from the commit's dataset_manifest.tsv
(download.sh checks everyone's data against it), so no data is downloaded,
and a commit takes about 10 seconds.

Usage (from the repo root):
    python harbor/digests.py <commit>                  # must be on origin/main
    python harbor/digests.py <commit> --ref my-branch  # for testing a branch
    python harbor/digests.py <commit> --output digests.json
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
INSTRUCTION_FLAGS = {  # prompt mode -> adapter.py flags
    "query": [],
    "query+description": ["--description"],
    "query+hints": ["--hints"],
    "query+description+hints": ["--description", "--hints"],
}

# Harbor's Packager.collect_files: the files of a task, and the ones it skips
# (DEFAULT_IGNORES; DAB's tasks have no .gitignore).
TASK_FILES = ("task.toml", "instruction.md", "README.md")
TASK_DIRS = ("environment", "tests", "solution", "steps")
IGNORED_DIRS = ("__pycache__",)
IGNORED_SUFFIXES = (".pyc", ".swp", ".swo", "~")
IGNORED_NAMES = (".DS_Store",)


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(REPO_ROOT), *args], capture_output=True)


def task_files(task_dir: Path) -> list[Path]:
    files = [task_dir / name for name in TASK_FILES if (task_dir / name).is_file()]
    for name in TASK_DIRS:
        if (task_dir / name).is_dir():
            files += [p for p in (task_dir / name).rglob("*") if p.is_file()]
    files = [f for f in files
             if not any(part in IGNORED_DIRS for part in f.relative_to(task_dir).parts)
             and not f.name.endswith(IGNORED_SUFFIXES) and f.name not in IGNORED_NAMES]
    return sorted(files, key=lambda f: f.relative_to(task_dir).as_posix())


class FileHashes:
    """SHA256 of files, each computed once (the generated tasks hard-link the
    same data files many times); the data files in dataset_manifest.tsv take
    the hash recorded there."""

    def __init__(self) -> None:
        self.by_inode: dict[tuple[int, int], str] = {}

    def set(self, path: Path, digest: str) -> None:
        st = path.stat()
        self.by_inode[(st.st_dev, st.st_ino)] = digest

    def __call__(self, path: Path) -> str:
        st = path.stat()
        key = (st.st_dev, st.st_ino)
        if key not in self.by_inode:
            h = hashlib.sha256()
            with path.open("rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            self.by_inode[key] = h.hexdigest()
        return self.by_inode[key]


def task_digest(task_dir: Path, file_hash: FileHashes) -> str:
    outer = hashlib.sha256()
    for f in task_files(task_dir):
        outer.update(f"{f.relative_to(task_dir).as_posix()}\0{file_hash(f)}\n".encode())
    return "sha256:" + outer.hexdigest()


def resolve_commit(commit: str, ref: str) -> str:
    """The full id of commit; raises ValueError unless it is on ref."""
    found = git("rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}")
    if found.returncode != 0:
        raise ValueError(f"unknown commit {commit!r} (try `git fetch origin`)")
    sha = found.stdout.decode().strip()
    if git("rev-parse", "--verify", "--quiet", ref).returncode != 0:
        raise ValueError(f"unknown branch {ref!r} (try `git fetch origin`)")
    if git("merge-base", "--is-ancestor", sha, ref).returncode != 0:
        raise ValueError(f"commit {sha[:12]} is not on {ref}")
    return sha


@contextlib.contextmanager
def tasks_at(commit: str, ref: str = "origin/main"):
    """Generate every task at commit (on ref), without the large data files,
    and yield {prompt mode: {task name: (task folder, digest)}}; the folders
    are deleted afterwards. Raises ValueError if commit is not on ref, or if
    its tasks cannot be generated."""
    sha = resolve_commit(commit, ref)
    with tempfile.TemporaryDirectory(prefix="dab-tasks-") as tmp:
        repo = Path(tmp) / "repo"
        repo.mkdir()
        # The commit's files, with Git LFS files as their small pointers.
        archive = subprocess.Popen(
            ["git", "-C", str(REPO_ROOT), "-c", "filter.lfs.smudge=", "-c", "filter.lfs.process=",
             "-c", "filter.lfs.required=false", "archive", sha], stdout=subprocess.PIPE)
        subprocess.run(["tar", "-x", "-C", str(repo)], stdin=archive.stdout, check=True)
        if archive.wait() != 0:
            raise RuntimeError(f"git archive {sha} failed")

        # Data files take their hash from the manifest; a file that is not in
        # git at all (only on Hugging Face) gets an empty stand-in to link.
        file_hash = FileHashes()
        for line in (repo / "dataset_manifest.tsv").read_text().splitlines():
            if not line or line.startswith("#"):
                continue
            path, digest, _ = line.split("\t")
            data = repo / path
            if not data.exists():
                data.parent.mkdir(parents=True, exist_ok=True)
                data.touch()
            file_hash.set(data, digest)

        result = {}
        for mode, flags in INSTRUCTION_FLAGS.items():
            out = Path(tmp) / "tasks"
            generated = subprocess.run([sys.executable, str(repo / "harbor" / "adapter.py"), *flags,
                                        "--output-dir", str(out)], capture_output=True, text=True)
            if generated.returncode != 0:  # e.g. a commit from before Harbor tasks
                raise ValueError(f"cannot generate the tasks of commit {sha[:12]}: "
                                 f"{(generated.stderr.strip().splitlines() or ['adapter.py failed'])[-1]}")
            result[mode] = {t.name: (t, task_digest(t, file_hash)) for t in sorted((out / mode).iterdir())}
        yield result


def digests_at(commit: str, ref: str = "origin/main") -> dict[str, dict[str, str]]:
    """{prompt mode: {task name: digest}} for every task at commit, which must be on ref.
    Raises ValueError if it is not, or if the commit's tasks cannot be generated."""
    with tasks_at(commit, ref) as tasks:
        return {mode: {name: digest for name, (_, digest) in by_name.items()}
                for mode, by_name in tasks.items()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("commit", help="the DAB commit, e.g. a job's DAB_COMMIT")
    parser.add_argument("--ref", default="origin/main",
                        help="the branch the commit must be on (default: origin/main)")
    parser.add_argument("--output", type=Path, help="write the digests to this JSON file (default: print)")
    args = parser.parse_args(argv)
    try:
        digests = digests_at(args.commit, args.ref)
    except ValueError as e:
        parser.error(str(e))
    text = json.dumps(digests, indent=2) + "\n"
    if args.output:
        args.output.write_text(text)
        print(f"{sum(map(len, digests.values()))} digests written to {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
