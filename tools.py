"""
Tools the Bug Hunter Agent can call during its investigation.

These are exposed as plain Python functions but described to the LLM in a
tool-style schema so it can request them by name with arguments.
"""

from __future__ import annotations

import ast
import io
import os
import subprocess
import sys
import textwrap
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from typing import Any


@dataclass
class ToolResult:
    """Uniform return type for every tool call so the agent can format it."""

    name: str
    args: dict[str, Any]
    output: str
    ok: bool = True


def read_file(path: str) -> ToolResult:
    """Return the contents of a source file with line numbers prepended."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        return ToolResult("read_file", {"path": path}, f"File not found: {path}", ok=False)

    numbered = "\n".join(
        f"{i + 1:4d}  {line}" for i, line in enumerate(text.splitlines())
    )
    return ToolResult("read_file", {"path": path}, numbered)


def static_check(path: str) -> ToolResult:
    """Run a lightweight AST-based static check looking for common smells.

    Catches: parse errors, bare `except:` blocks, `int(...)` calls without
    try/except, `random.randint` calls at module scope (Streamlit anti-pattern),
    and the presence of HIGHER/LOWER hint strings near a 'secret' reference
    (a heuristic that tells the agent to look at hint direction).
    """
    try:
        with open(path, "r", encoding="utf-8") as f:
            source = f.read()
    except FileNotFoundError:
        return ToolResult("static_check", {"path": path}, f"File not found: {path}", ok=False)

    findings: list[str] = []

    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        return ToolResult(
            "static_check",
            {"path": path},
            f"SyntaxError at line {e.lineno}: {e.msg}",
            ok=False,
        )

    # Collect int() calls protected by a Try block — those are safe.
    safe_int_calls: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Try):
            for child in ast.walk(node):
                if (
                    isinstance(child, ast.Call)
                    and isinstance(child.func, ast.Name)
                    and child.func.id == "int"
                ):
                    safe_int_calls.add(id(child))

    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            findings.append(f"line {node.lineno}: bare 'except:' clause (catches everything)")

        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "int"
            and id(node) not in safe_int_calls
        ):
            findings.append(
                f"line {node.lineno}: int() call without surrounding try/except — "
                "may raise ValueError on non-numeric input"
            )

        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "randint"
        ):
            findings.append(
                f"line {node.lineno}: random.randint() — verify it's not at module scope "
                "in a Streamlit app (would re-roll on every rerun)"
            )

    # Heuristic: guessing-game hint strings. If both 'HIGHER' and 'LOWER'
    # appear near a 'secret' reference, the agent should verify hint direction.
    upper_source = source.upper()
    if "HIGHER" in upper_source and "LOWER" in upper_source and "SECRET" in upper_source:
        findings.append(
            "module: contains both 'HIGHER' and 'LOWER' hint strings near 'secret' — "
            "verify each hint is on the correct branch of the comparison"
        )

    output = "No static smells detected." if not findings else "\n".join(findings)
    return ToolResult("static_check", {"path": path}, output)


def run_tests(test_path: str = "tests") -> ToolResult:
    """Run pytest against a path and return the captured output."""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pytest", test_path, "-v", "--tb=short", "--no-header"],
            capture_output=True,
            text=True,
            timeout=60,
            cwd=os.getcwd(),
        )
        output = (result.stdout or "") + (result.stderr or "")
        return ToolResult(
            "run_tests",
            {"test_path": test_path},
            output[-4000:],
            ok=(result.returncode == 0),
        )
    except subprocess.TimeoutExpired:
        return ToolResult("run_tests", {"test_path": test_path}, "Tests timed out.", ok=False)
    except FileNotFoundError:
        return ToolResult(
            "run_tests", {"test_path": test_path}, "pytest not installed.", ok=False
        )


def try_function(module_path: str, function_name: str, *args) -> ToolResult:
    """Import a function from a file path and execute it with the given args.

    Captures stdout, stderr, return value, and any exception so the agent
    can verify a hypothesis quickly without writing a full test.
    """
    import importlib.util

    spec = importlib.util.spec_from_file_location("dyn_mod", module_path)
    if spec is None or spec.loader is None:
        return ToolResult(
            "try_function",
            {"module_path": module_path, "function_name": function_name, "args": args},
            f"Could not load module from {module_path}",
            ok=False,
        )
    module = importlib.util.module_from_spec(spec)

    out, err = io.StringIO(), io.StringIO()
    try:
        with redirect_stdout(out), redirect_stderr(err):
            spec.loader.exec_module(module)
            fn = getattr(module, function_name)
            value = fn(*args)
        body = textwrap.dedent(
            f"""\
            return_value: {value!r}
            stdout: {out.getvalue()!r}
            stderr: {err.getvalue()!r}
            """
        )
        return ToolResult(
            "try_function",
            {"module_path": module_path, "function_name": function_name, "args": args},
            body,
        )
    except Exception as e:  # noqa: BLE001 — agent needs to *see* the exception
        return ToolResult(
            "try_function",
            {"module_path": module_path, "function_name": function_name, "args": args},
            f"{type(e).__name__}: {e}",
            ok=False,
        )


TOOLS = {
    "read_file": read_file,
    "static_check": static_check,
    "run_tests": run_tests,
    "try_function": try_function,
}


TOOL_DESCRIPTIONS = """\
You have access to the following tools. To call one, emit a JSON object on its
own line with the keys "tool" and "args". Example:
  {"tool": "read_file", "args": {"path": "game/logic_utils.py"}}

Available tools:
  - read_file(path: str) -> file contents with line numbers
  - static_check(path: str) -> lightweight AST-level smell report
  - run_tests(test_path: str = "tests") -> pytest output and pass/fail status
  - try_function(module_path: str, function_name: str, *args) -> live execution result
"""
