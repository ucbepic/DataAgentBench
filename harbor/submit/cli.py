# Copied from harbor-framework/terminal-bench, leaderboard/src/leaderboard/cli.py
# at commit 8d13a232511b6eb7ce4e2b68ec0decd53df72cc5, under the Apache License 2.0
# (harbor/audit/LICENSE). Changed for DataAgentBench (DAB); see git history.
"""Submit Harbor runs of DAB to the leaderboard.

Three steps (each also runnable on its own):

    python harbor/submit/cli.py filter <job-links...>   # Hub jobs -> submission JSON files
    python harbor/submit/cli.py metadata <files...>     # fill the submitter's fields
    python harbor/submit/cli.py open-prs <files...>     # static audit, then one PR per file

or the whole pipeline in one go on exactly the files `filter` writes:

    python harbor/submit/cli.py submit <job-links...>

The jobs must already be on the Harbor Hub (python harbor/upload.py <job>
uploads one and prints its link). The submission files go in
submissions/harbor/. Opening the PR starts the leaderboard workflow; the
CI-side steps (/check, /audit, /eval, /apply) live in harbor/audit/ and
.github/scripts/.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from display_metadata import FIELDS, fill_display_metadata  # noqa: E402
from filter import DEFAULT_SUBMISSIONS_DIR, filter_jobs  # noqa: E402
from submission_prs import open_submission_prs  # noqa: E402


def _hint(text: str) -> None:
    print(text, file=sys.stderr)


def _metadata_args(ap: argparse.ArgumentParser) -> None:
    for field, label, _ in FIELDS:
        ap.add_argument(f"--{field.replace('_', '-')}", help=f"{label} (asked for if not given)")


def _pr_args(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--base", default="main", help="Base branch each PR is branched from (default main).")
    ap.add_argument("--ref", default="origin/main",
                    help="the branch the static audit checks DAB commits against (default origin/main)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("filter", help="Split Hub jobs into one submission JSON per (agent, agent version, model, effort).")
    p.add_argument("links", nargs="+", help="Hub job links or bare UUIDs.")
    p.add_argument("--submissions-dir", type=Path, default=DEFAULT_SUBMISSIONS_DIR,
                   help="Directory the submission JSONs go into.")

    p = sub.add_parser("metadata", help="Fill the submitter's fields on submission files.")
    p.add_argument("paths", nargs="+", type=Path, help="Submission JSON file(s).")
    _metadata_args(p)

    p = sub.add_parser("open-prs", help="Run the static audit, then open one PR per submission file.")
    p.add_argument("paths", nargs="+", type=Path, help="Submission JSON file(s).")
    _pr_args(p)

    p = sub.add_parser("submit", help="Full pipeline: filter -> metadata -> open-prs, on the files filter wrote.")
    p.add_argument("links", nargs="+", help="Hub job links or bare UUIDs.")
    p.add_argument("--submissions-dir", type=Path, default=DEFAULT_SUBMISSIONS_DIR,
                   help="Directory the submission JSONs go into.")
    _metadata_args(p)
    _pr_args(p)

    args = ap.parse_args()
    given = {f: getattr(args, f, None) for f, _, _ in FIELDS}

    if args.command == "filter":
        written = filter_jobs(args.links, args.submissions_dir)
        _hint("\nFill the submitter's fields by running:\n"
              f"  python harbor/submit/cli.py metadata {' '.join(map(str, written))}")
    elif args.command == "metadata":
        fill_display_metadata(args.paths, given)
        _hint("\nOpen a PR for each submission by running:\n"
              f"  python harbor/submit/cli.py open-prs {' '.join(map(str, args.paths))}")
    elif args.command == "open-prs":
        open_submission_prs(args.paths, args.base, args.ref)
    else:
        written = filter_jobs(args.links, args.submissions_dir)
        if not written:
            sys.exit(1)
        _hint("")
        fill_display_metadata(written, given)
        _hint("")
        open_submission_prs(written, args.base, args.ref)


if __name__ == "__main__":
    main()
