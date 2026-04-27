"""
Run the Bug Hunter agent against the buggy starter (default) or against
Satya's fixed code (regression mode).

Usage:
    python main.py                     # investigate the original buggy starter (demo mode)
    python main.py --fixed             # investigate Satya's fixed Project 1 code
    python main.py --target path.py    # investigate any other file
    python main.py --quiet             # suppress step-by-step trace
"""

from __future__ import annotations

import argparse
import os

from src.agent import BugHunterAgent, save_trace


BUGGY_TARGETS = [
    "samples/buggy_versions/app.py",
    "samples/buggy_versions/logic_utils.py",
]
FIXED_TARGETS = [
    "game/app.py",
    "game/logic_utils.py",
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Bug Hunter Agent")
    parser.add_argument(
        "--target",
        action="append",
        default=None,
        help="Files to investigate (can be passed multiple times)",
    )
    parser.add_argument(
        "--fixed",
        action="store_true",
        help="Investigate Satya's fixed code instead of the buggy starter (regression check)",
    )
    parser.add_argument("--quiet", action="store_true", help="Suppress step-by-step trace")
    parser.add_argument(
        "--trace-path",
        default="assets/last_run_trace.jsonl",
        help="Where to save the JSONL trace of the run",
    )
    args = parser.parse_args()

    if args.target:
        targets = args.target
        mode = "custom targets"
    elif args.fixed:
        targets = FIXED_TARGETS
        mode = "fixed code (regression check)"
    else:
        targets = BUGGY_TARGETS
        mode = "buggy starter (demo mode)"

    print("=" * 70)
    print(f" Bug Hunter Agent — {mode}")
    print(" Investigating:")
    for t in targets:
        print(f"   - {t}")
    print("=" * 70)
    if not os.environ.get("GEMINI_API_KEY"):
        print("(GEMINI_API_KEY not set — running in deterministic stub mode.)")
    print()

    agent = BugHunterAgent(target_paths=targets, verbose=not args.quiet)
    run = agent.run_pipeline()

    save_trace(run, args.trace_path)

    print("\n" + "=" * 70)
    print(" FINAL REPORT")
    print("=" * 70)
    print(run.report_md)
    print()
    print(
        f"[summary] {len(run.approved)} approved bug(s), "
        f"{len(run.rejected)} rejected, "
        f"iterations={run.iterations}, stub_used={run.used_stub}"
    )
    print(f"[trace]   {args.trace_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
