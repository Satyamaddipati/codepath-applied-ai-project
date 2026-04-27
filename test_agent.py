"""Tests for the Bug Hunter Agent and the underlying tools.

Run with: pytest -v

These run in stub mode (no API key required) and verify the full pipeline
against both the buggy starter (must find bugs) and Satya's fixed code
(must find none).
"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.agent import BugHunterAgent
from src.llm_client import parse_json_response
from src.tools import read_file, static_check, try_function


# ------ tool tests ------


def test_read_file_returns_numbered_content():
    result = read_file("game/logic_utils.py")
    assert result.ok is True
    assert "check_guess" in result.output
    assert result.output.lstrip().startswith("1")  # line numbers prepended


def test_read_file_handles_missing_file():
    result = read_file("game/does_not_exist.py")
    assert result.ok is False
    assert "not found" in result.output.lower()


def test_static_check_flags_buggy_starter():
    """Buggy logic_utils has an unguarded int() and the HIGHER/LOWER hint smell."""
    result = static_check("samples/buggy_versions/logic_utils.py")
    assert result.ok is True
    assert "int()" in result.output
    assert "HIGHER" in result.output and "LOWER" in result.output


def test_static_check_clean_on_fixed_code():
    """Fixed logic_utils wraps int() in try/except — no int() smell expected."""
    result = static_check("game/logic_utils.py")
    assert result.ok is True
    # The HIGHER/LOWER heuristic still fires (they're in the source), but
    # the int() smell should be absent because the call is inside a try block.
    assert "int() call without surrounding try/except" not in result.output


def test_try_function_captures_value_error_on_buggy_parse_guess():
    """Buggy parse_guess('abc') should raise — try_function must capture it."""
    result = try_function(
        "samples/buggy_versions/logic_utils.py", "parse_guess", "abc"
    )
    assert result.ok is False
    assert "ValueError" in result.output


def test_try_function_returns_value_on_fixed_parse_guess():
    """Fixed parse_guess('abc') must return (False, None, error) without raising."""
    result = try_function("game/logic_utils.py", "parse_guess", "abc")
    assert result.ok is True
    assert "False" in result.output


def test_try_function_confirms_inverted_hint_on_buggy_check_guess():
    """Buggy check_guess(60, 30) returns 'Go HIGHER!' (the inversion bug)."""
    result = try_function(
        "samples/buggy_versions/logic_utils.py", "check_guess", 60, 30
    )
    assert result.ok is True
    assert "HIGHER" in result.output


def test_try_function_confirms_correct_hint_on_fixed_check_guess():
    """Fixed check_guess(60, 30) returns 'Go LOWER!' — the correct hint."""
    result = try_function("game/logic_utils.py", "check_guess", 60, 30)
    assert result.ok is True
    assert "LOWER" in result.output


# ------ llm client tests ------


def test_parse_json_response_handles_fences():
    text = "```json\n{\"plan\": [\"a\", \"b\"]}\n```"
    parsed = parse_json_response(text)
    assert parsed == {"plan": ["a", "b"]}


def test_parse_json_response_handles_prose_around_json():
    text = "Sure, here's the plan: {\"plan\": [\"step one\"]} hope this helps!"
    parsed = parse_json_response(text)
    assert parsed == {"plan": ["step one"]}


def test_parse_json_response_returns_none_on_garbage():
    assert parse_json_response("definitely not json") is None


# ------ end-to-end agent tests ------


def test_agent_finds_bugs_in_buggy_starter():
    """End-to-end: agent run against the buggy starter must surface multiple bugs."""
    os.environ.pop("GEMINI_API_KEY", None)

    agent = BugHunterAgent(
        target_paths=[
            "samples/buggy_versions/app.py",
            "samples/buggy_versions/logic_utils.py",
        ],
        verbose=False,
    )
    run = agent.run_pipeline()

    assert len(run.plan) >= 3
    assert len(run.bugs) >= 3
    assert len(run.approved) >= 3

    categories = {b.get("category") for b in run.bugs}
    # State, logic, and input_validation bugs all expected from the starter
    assert {"state", "logic", "input_validation"}.issubset(categories)

    assert "Bug Report" in run.report_md
    steps = {e.step for e in run.trace}
    assert {"PLAN", "HYPOTHESIZE", "CRITIQUE", "REPORT"}.issubset(steps)


def test_agent_finds_no_bugs_in_fixed_code():
    """Regression check: agent run against Satya's fixed code must report 0 bugs."""
    os.environ.pop("GEMINI_API_KEY", None)

    agent = BugHunterAgent(
        target_paths=["game/app.py", "game/logic_utils.py"], verbose=False
    )
    run = agent.run_pipeline()

    assert len(run.bugs) == 0, (
        f"Expected 0 bugs in fixed code; agent reported: "
        f"{[b.get('title') for b in run.bugs]}"
    )
    assert "No bugs were found" in run.report_md


def test_agent_uses_stub_when_no_api_key():
    os.environ.pop("GEMINI_API_KEY", None)
    agent = BugHunterAgent(
        target_paths=["game/logic_utils.py"], verbose=False
    )
    run = agent.run_pipeline()
    assert run.used_stub is True


# ------ original Project 1 game-logic tests (carried over) ------
# These verify the FIXED game logic still behaves correctly. They are the
# tests Satya wrote during Project 1 to lock in the bug fixes.


def test_check_guess_high_returns_lower_hint():
    from game.logic_utils import check_guess
    result, message = check_guess(60, 30)
    assert result == "wrong"
    assert "LOWER" in message


def test_check_guess_low_returns_higher_hint():
    from game.logic_utils import check_guess
    result, message = check_guess(10, 30)
    assert result == "wrong"
    assert "HIGHER" in message


def test_check_guess_correct_returns_win():
    from game.logic_utils import check_guess
    result, _ = check_guess(42, 42)
    assert result == "win"


def test_normal_difficulty_range():
    from game.logic_utils import get_range_for_difficulty
    assert get_range_for_difficulty("Normal") == (1, 50)


def test_hard_difficulty_range():
    from game.logic_utils import get_range_for_difficulty
    assert get_range_for_difficulty("Hard") == (1, 100)


def test_parse_guess_rejects_non_numeric():
    from game.logic_utils import parse_guess
    ok, value, err = parse_guess("abc")
    assert ok is False
    assert value is None
    assert err is not None
