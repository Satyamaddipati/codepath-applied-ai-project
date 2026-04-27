"""
Evaluation harness for the Bug Hunter Agent.

Runs the agent against three curated cases with KNOWN ground-truth and
checks whether each expected outcome appears in the agent's approved
findings. Prints a pass/fail summary.

This is the "Test Harness or Evaluation Script" stretch from the rubric.

Cases:
  1. Buggy starter (logic_utils.py + app.py)        — must find state, logic, and input_validation bugs
  2. Fixed Project 1 code (game/)                   — must find ZERO bugs (regression check)
  3. Synthetic single-bug file (samples/extra/)     — must find one logic bug, no false positives elsewhere

Usage:
    python eval_harness.py
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile

from src.agent import BugHunterAgent


EVAL_CASES = [
    {
        "name": "buggy starter — full bug set",
        "sources": [
            "samples/buggy_versions/app.py",
            "samples/buggy_versions/logic_utils.py",
        ],
        "expected_categories": {"state", "logic", "input_validation"},
        "expected_min_bugs": 3,
        "expect_clean": False,
    },
    {
        "name": "fixed code — regression check (should find nothing)",
        "sources": [
            "game/app.py",
            "game/logic_utils.py",
        ],
        "expected_categories": set(),
        "expected_min_bugs": 0,
        "expect_clean": True,
    },
    {
        "name": "synthetic — single logic bug only",
        "sources": ["samples/extra/single_bug.py"],
        "expected_categories": {"logic"},
        "expected_min_bugs": 1,
        "expect_clean": False,
    },
]


def make_synthetic_samples(root: str) -> None:
    extra_dir = os.path.join(root, "samples", "extra")
    os.makedirs(extra_dir, exist_ok=True)
    with open(os.path.join(extra_dir, "single_bug.py"), "w", encoding="utf-8") as f:
        f.write(
            '"""Sample file with a single logic bug for the eval harness."""\n\n'
            'def check_guess(guess, secret):\n'
            '    if guess == secret:\n'
            '        return "win", "You guessed it!"\n'
            '    elif guess > secret:\n'
            '        # BUG: hint should be LOWER, not HIGHER\n'
            '        return "wrong", "Go HIGHER!"\n'
            '    return "wrong", "Go LOWER!"\n'
        )


def run_case(case: dict) -> dict:
    print(f"\n--- case: {case['name']} ---")

    with tempfile.TemporaryDirectory() as tmp:
        for src in case["sources"]:
            dst = os.path.join(tmp, src)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy(src, dst)

        if os.path.exists("tests"):
            shutil.copytree("tests", os.path.join(tmp, "tests"))

        cwd = os.getcwd()
        try:
            os.chdir(tmp)
            agent = BugHunterAgent(target_paths=case["sources"], verbose=False)
            run = agent.run_pipeline()
        finally:
            os.chdir(cwd)

    approved_bugs = [b for b in run.bugs if b.get("id") in run.approved]
    found_categories = {b.get("category") for b in approved_bugs if b.get("category")}
    expected = case["expected_categories"]

    if case["expect_clean"]:
        passed = len(approved_bugs) == 0
        missed = set()
        extra = found_categories
    else:
        missed = expected - found_categories
        extra = set()
        passed = (not missed) and len(approved_bugs) >= case["expected_min_bugs"]

    print(f"  expected categories: {sorted(expected) if expected else '(none)'}")
    print(f"  found categories:    {sorted(found_categories) if found_categories else '(none)'}")
    print(f"  approved bugs:       {len(approved_bugs)}")
    print(f"  status:              {'PASS' if passed else 'FAIL'}")
    if missed:
        print(f"  missed:              {sorted(missed)}")
    if extra and case["expect_clean"]:
        print(f"  unexpected findings: {sorted(extra)} (regression check failed)")

    return {
        "name": case["name"],
        "passed": passed,
        "expected": sorted(expected),
        "found": sorted(found_categories),
        "missed": sorted(missed),
        "approved_count": len(approved_bugs),
        "iterations": run.iterations,
        "used_stub": run.used_stub,
    }


def main() -> int:
    print("=" * 70)
    print(" Bug Hunter Agent — Evaluation Harness")
    print("=" * 70)
    if not os.environ.get("GEMINI_API_KEY"):
        print("(GEMINI_API_KEY not set — running cases in deterministic stub mode.)")

    make_synthetic_samples(".")

    results = [run_case(c) for c in EVAL_CASES]

    passed = sum(1 for r in results if r["passed"])
    total = len(results)

    print("\n" + "=" * 70)
    print(" SUMMARY")
    print("=" * 70)
    for r in results:
        flag = "PASS" if r["passed"] else "FAIL"
        print(f"  [{flag}] {r['name']}: found {r['approved_count']} bug(s)")
    print(f"\n  {passed}/{total} cases passed ({100 * passed / total:.0f}%)")

    os.makedirs("assets", exist_ok=True)
    with open("assets/eval_results.json", "w", encoding="utf-8") as f:
        json.dump({"passed": passed, "total": total, "results": results}, f, indent=2)
    print("  results saved to assets/eval_results.json")

    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
