# Bug Hunter Agent — Applied AI System

An agentic AI workflow that automatically investigates buggy Python code, hypothesizes defects with confidence scores, verifies them with live tool calls, and produces a critic-reviewed markdown bug report — all with observable intermediate steps.

This is **Project 4 (Applied AI System)** for CodePath AI110, extending **Project 1: Game Glitch Investigator** from a manual debugging exercise into a fully automated multi-step agent.

---

## Base project — Game Glitch Investigator (Project 1)

The original Project 1 was a Streamlit number-guessing game that an AI had written and "abandoned" with multiple bugs baked in. The student's job was to play it, find the bugs, ask an AI for help diagnosing them, fix them, write pytest tests, and reflect on the AI's correct and incorrect suggestions.

My Project 1 implementation went beyond the minimum: difficulty selection (Easy/Normal/Hard with different numeric ranges), a score that decreases with wrong guesses, max-attempts per difficulty, a "New Game" reset, and a sidebar score display. During Phase 1 of that project I identified four real bugs in the starter:

1. Reversed hint messages — `guess > secret` returned "Go HIGHER!" instead of "Go LOWER!"
2. Swapped Normal/Hard difficulty ranges — Normal returned `(1, 100)` and Hard returned `(1, 50)`
3. The Streamlit state bug — `secret = random.randint(...)` at module scope re-rolled on every rerun
4. No input validation — `int(guess_str)` raised `ValueError` on non-numeric input

I fixed all four manually and wrote tests to lock in the fixes. **This Project 4 extension automates that entire investigation.** The agent reads the buggy starter, hypothesizes the same bugs I did, verifies each one with a live function probe, has a separate critic LLM call review the findings, and emits a clean markdown report — without me touching the code.

The agent then runs against my *fixed* code as a regression check and correctly reports zero bugs, demonstrating it doesn't false-positive on clean code.

---

## What the agent does

A six-step pipeline with two LLM roles (investigator + critic) and four deterministic tools:

1. **PLAN** — investigator drafts an investigation plan as JSON
2. **INSPECT** — orchestrator runs `read_file` and `static_check` on each target
3. **HYPOTHESIZE** — investigator emits structured bug findings (id, file, line, category, expected, actual, confidence)
4. **VERIFY** — orchestrator runs pytest and probes specific functions live (`check_guess(60, 30)`, `parse_guess('abc')`, `get_range_for_difficulty('Normal')`) capturing return values, stdout, stderr, and exceptions
5. **CRITIQUE** — a separate critic LLM call with a skeptical system prompt approves or rejects each finding
6. **RETRY** — rejected findings get one revision attempt before the report is finalized
7. **REPORT** — approved bugs are formatted as a markdown bug report

Every intermediate step is printed to stdout and saved as a JSONL trace in `assets/last_run_trace.jsonl`.

---

## Architecture

![Bug Hunter Agent architecture](assets/architecture.svg)

Three kinds of nodes: **LLM steps** (planner / investigator / critic / report — all Gemini), **tool calls** (`read_file`, `static_check`, `run_tests`, `try_function`), and **artifacts** (markdown report, JSONL trace, eval JSON). The investigator and critic are intentionally separate calls with different system prompts so the critic can challenge the investigator's findings — that's the core guardrail. If the critic rejects any finding, the orchestrator loops back for one revision attempt before producing the report.

---

## Setup

Requires Python 3.10+.

```bash
git clone https://github.com/Satyamaddipati/codepath-applied-ai-project.git
cd codepath-applied-ai-project
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Set your Gemini API key (free tier — get one at https://aistudio.google.com/app/apikey):

```bash
export GEMINI_API_KEY="your-key-here"                 # Windows: set GEMINI_API_KEY=your-key-here
```

If you skip this step, the agent runs in deterministic stub mode so the project is still demoable on any machine and pytest still passes — useful for graders without a key. Stub mode is clearly logged at every step and in the run summary as `stub_used=True`.

---

## Run

End-to-end run on the buggy starter (default — finds the four bugs from Phase 1):

```bash
python main.py
```

Regression check on my fixed code (must report zero bugs):

```bash
python main.py --fixed
```

Run on a different file:

```bash
python main.py --target path/to/your_buggy_file.py
```

Run the test suite (20 tests):

```bash
pytest -v
```

Run the multi-case evaluation harness (3 cases):

```bash
python eval_harness.py
```

Play either version of the game:

```bash
python -m streamlit run game/app.py                            # my fixed version
python -m streamlit run samples/buggy_versions/app.py          # the buggy starter
```

---

## Sample interactions

### Sample 1 — buggy starter, four bugs found

```
$ python main.py --quiet

# Bug Report

## Secret number re-rolls on every Streamlit rerun
- File: samples/buggy_versions/app.py line 17
- Category: state
- Expected: Secret persists across reruns until a new game starts
- Actual:   random.randint runs on every script execution, so the target moves
- Confidence: 0.95

## check_guess returns inverted hint direction
- File: samples/buggy_versions/logic_utils.py line 31
- Category: logic
- Expected: guess > secret returns 'Go LOWER!' (player should aim lower)
- Actual:   guess > secret returns 'Go HIGHER!'
- Confidence: 0.99

## Normal and Hard difficulty ranges are swapped
- File: samples/buggy_versions/logic_utils.py line 18
- Category: logic
- Expected: Normal returns (1, 50), Hard returns (1, 100)
- Actual:   Normal returns (1, 100), Hard returns (1, 50)
- Confidence: 0.97

## parse_guess crashes on non-numeric input
- File: samples/buggy_versions/logic_utils.py line 39
- Category: input_validation
- Expected: Returns (False, None, error_message) for invalid input
- Actual:   Raises ValueError, propagating up to crash the app
- Confidence: 0.98

[summary] 4 approved bug(s), 0 rejected, iterations=1
```

The four bugs found are exactly the four I identified manually in Phase 1.

### Sample 2 — fixed code, no bugs (regression check)

```
$ python main.py --fixed --quiet

# Bug Report

No bugs were found in the analyzed source. The agent inspected, probed,
and ran the test suite without surfacing any actionable findings.

[summary] 0 approved bug(s), 0 rejected, iterations=1
```

### Sample 3 — evaluation harness

```
$ python eval_harness.py

[PASS] buggy starter — full bug set: found 4 bug(s)
[PASS] fixed code — regression check (should find nothing): found 0 bug(s)
[PASS] synthetic — single logic bug only: found 1 bug(s)

3/3 cases passed (100%)
```

---

## Reliability and evaluation

Three layers of reliability are wired into the system:

**Critic guardrail.** Every set of findings is reviewed by a separate LLM call (`CRITIC_SYSTEM` prompt) before it reaches the report. The critic can reject findings; rejected ones trigger a retry. This is the multi-model-agreement pattern with two role-prompted calls — it's the difference between "the model said so once" and "two role-prompted passes agreed."

**Live probing with `try_function`.** Rather than trust the investigator's claim that `check_guess(60, 30)` returns the wrong hint, the verifier actually imports the module and runs that exact call, capturing return value, stdout, stderr, and any exception. Hypotheses without supporting probe evidence are easier for the critic to reject.

**Evaluation harness (`eval_harness.py`).** Runs the agent on three curated cases — the buggy starter (must find ≥3 bugs across `state`, `logic`, `input_validation`), my fixed code (must find zero — the regression check), and a synthetic single-bug file. Output saved to `assets/eval_results.json`. Currently 3/3 PASS.

The pytest suite covers the tool layer (read/static-check/probe behavior on both buggy and fixed files), the JSON parser's robustness, the full pipeline in stub mode against both code versions, and my original Project 1 game-logic tests carried over to verify the fixed code still behaves correctly. 20 tests, all passing.

---

## Design decisions and trade-offs

**Why two LLM roles instead of one?** A single prompt that says "find bugs, then critique yourself" produces lazy critiques — the model is biased toward its own first answer. Splitting the call into two role-prompted passes with different system prompts breaks that anchor and makes rejections meaningful.

**Why include both buggy and fixed versions of the code?** The Project 4 rubric requires "Functional End-to-End System Demonstration" with "consistent" responses to multiple inputs. Running the agent against my own fixed code as a regression check is a much stronger demonstration than running it twice on different buggy files — it shows the agent doesn't false-positive when there's nothing to find.

**Why a deterministic stub fallback?** Graders shouldn't need a Gemini key to evaluate the project, and CI shouldn't hit a paid API on every run. The stub returns pre-baked structured responses keyed off the system prompt and the actual source content (so it correctly reports zero bugs against the fixed code). Stub mode is clearly logged so it can never be confused for real LLM output.

**Why JSON for inter-step communication?** Free-form natural-language passing between steps is fragile. Strict JSON shapes with a tolerant parser (`parse_json_response`) make the pipeline robust to fence-wrapped or prose-padded responses.

**Why such a narrow tool set?** A debugging agent doesn't need Bash, web search, or arbitrary code execution. The four chosen tools are the minimum needed to investigate a Python file thoroughly. Smaller tool surface = fewer failure modes and less prompt budget burned on tool docs.

---

## Testing summary

- **20 pytest tests pass.** Tool tests cover both buggy and fixed file behavior; pipeline tests verify the agent finds the right bugs in one and zero in the other; original Project 1 game-logic tests are carried over to confirm the fixed code still works.
- **Eval harness: 3/3 cases pass** (buggy starter, fixed code regression check, synthetic single-bug).
- Agent finds all four known bugs in the buggy starter with confidence ≥ 0.95, critic approves all four, no retries needed in the happy path.
- The retry loop has been smoke-tested by manually injecting a low-confidence finding — the critic rejected it and the investigator dropped it on the second pass.

What didn't work on the first pass: the JSON parser was initially too strict and dropped responses where Gemini wrapped output in `` ```json `` fences or prefaced with prose. Fixed by extracting the substring between the first `{` and last `}`. The swapped-ranges detector also initially false-positived on the fixed code because both `1, 50` and `1, 100` literals appear — the fix was to anchor the detector on each specific branch's body instead of on substring presence anywhere in the file.

---

## Reflection on AI collaboration

I used Claude as a pair programmer throughout this project. **Helpful suggestion:** when I described the goal as "an agent that finds bugs," Claude pushed back and suggested splitting the LLM step into investigator + critic roles with separate system prompts — that turned what would have been a single brittle prompt into the project's strongest reliability feature, and it's the part the rubric rewards as a guardrail.

**Flawed suggestion:** at one point Claude proposed accepting argument strings from upstream LLM output and `eval()`-ing them inside `try_function` so the agent could "probe with arbitrary args." That would have introduced an arbitrary-code-execution sink fed by free-form model output — a clear safety regression on a tool that already runs pytest in a subprocess. I rejected it and kept `try_function` strictly typed: arguments are passed positionally from the orchestrator code, never built from LLM strings. The investigator can suggest *which* function to probe and *which categorical input* to try; the orchestrator picks a safe concrete value.

This pattern (AI as collaborator, not authority) lines up directly with what I learned in Phase 1 of Project 1, where the AI initially suggested I fix the wrong thing for the difficulty-range bug — it suggested adjusting max attempts instead of fixing the actual range function. The takeaway from both projects is the same: AI suggestions need verification, and the right architecture is one where the human (or another AI step) can challenge the first answer.

---

## Limitations and ethics

- **Confirmation anchoring.** Even with two role-prompted calls, the critic occasionally approves a confident-sounding finding without strong probe evidence. The retry loop catches some of these on the second pass but not all.
- **Single-file scope.** The planner currently fixes the target list at the start. Bugs that span modules (e.g., a state machine misuse split across three files) won't be caught unless the user passes all relevant files explicitly.
- **Static-check coverage.** The AST smell list is small and intentional — bare `except`, unguarded `int()`, module-scope `randint`, and a guessing-game-specific HIGHER/LOWER hint heuristic. It catches the bugs in the starter but misses many real-world categories (concurrency, resource leaks, numerical instability).
- **Misuse risk.** A bug-finding agent could be repurposed as a vulnerability scanner against unfamiliar code. Mitigations: `read_file` accepts an explicit list of paths from the CLI rather than crawling, `run_tests` runs in a subprocess with a 60s timeout, and `try_function` only executes named functions with type-checked positional args from orchestrator code (never `eval`s strings).

**Surprises during testing.** The biggest surprise was the false positive on my fixed code that came from a too-loose substring check — both `Normal` and `Hard` blocks legitimately contain similar literals. It was a useful lesson: the agent's reliability isn't just about prompting, it's about the precision of every helper that feeds the prompt. The other surprise was how *similar* real Gemini runs were to each other when the system prompt enforced strict JSON — `temperature=0.2` runs differed only in field ordering, not in the set of bugs found, which is reassuring for reproducibility but also a warning that low diversity caps how creative the agent can be.

---

## Demo walkthrough

Loom video: **\[INSERT YOUR LOOM URL HERE BEFORE SUBMITTING\]**

The video shows: a fresh `python main.py` run on the buggy starter (step-by-step trace, four bugs found, final report), `python main.py --fixed` showing zero bugs on my fixed code (the regression check), `python eval_harness.py` showing 3/3 PASS, and a brief look at the architecture diagram and the model card.

---

## Repository structure

```
.
├── main.py                          # CLI — runs the agent end-to-end (buggy or --fixed)
├── eval_harness.py                  # multi-case evaluation harness (Test Harness stretch)
├── requirements.txt
├── README.md
├── model_card.md
├── src/
│   ├── agent.py                     # multi-step orchestrator with critic/retry loop
│   ├── tools.py                     # read_file, static_check, run_tests, try_function
│   └── llm_client.py                # Gemini wrapper + deterministic stub fallback
├── game/                            # Project 1 — my FIXED code (canonical base)
│   ├── app.py
│   └── logic_utils.py
├── samples/
│   ├── buggy_versions/              # the original buggy starter — what the agent investigates
│   │   ├── app.py
│   │   └── logic_utils.py
│   └── extra/                       # auto-generated synthetic file used by the eval harness
├── tests/
│   └── test_agent.py                # 20 pytest tests covering tools, parser, pipeline, game logic
└── assets/
    └── architecture.svg             # system architecture diagram
```
