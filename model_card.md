# Model Card — Bug Hunter Agent

## System overview

An LLM-driven multi-step agent that investigates Python source files for bugs. It uses Google Gemini (`gemini-2.5-flash`) in two distinct roles — investigator and critic — wrapped around four deterministic tools (file read, AST static check, pytest runner, live function probe). The system extends my Project 1 (Game Glitch Investigator) implementation, turning the manual debugging workflow I did in Phase 1 into an automated agentic pipeline.

## Intended use

- Educational demonstration of agentic workflows on a small, well-understood codebase.
- Fast triage of a single Python file or small module to surface obvious bugs (state mutation, inverted logic, missing input validation, swapped branches, simple exception leaks).
- Regression check: running the agent against fixed code to confirm it doesn't false-positive.

## Out-of-scope use

- Security auditing or vulnerability scanning of unfamiliar code.
- Production CI gating — the agent is a triage assistant, not a replacement for Ruff, mypy, Bandit, or human code review.
- Languages other than Python — the AST checker and probes are Python-specific.

## Inputs and outputs

- **Inputs:** one or more file paths to Python source files.
- **Outputs:** a structured list of bug findings (id, file, line, category, expected, actual, confidence), a markdown bug report, and a JSONL trace of every agent step.

## How it works (plain language)

The agent runs a six-step workflow. A planner LLM call drafts an investigation plan. The orchestrator runs `read_file` and `static_check` on each target and feeds the results to an investigator LLM call, which emits structured bug hypotheses as JSON. The orchestrator verifies each hypothesis by running pytest and live function probes whose return values, stdout, stderr, and exceptions are captured. A separate critic LLM call reviews the findings and approves or rejects each one. Rejected findings trigger one retry. Finally, a report step formats the approved bugs as markdown.

## Reflection prompts (rubric-required)

### How I used AI during development

I used Claude as a pair programmer for design pushback, code drafting, and naming. Claude proposed the investigator/critic split as a guardrail — that turned out to be the project's strongest reliability feature. Claude also drafted the initial AST static checker, which I then narrowed to the four smells most relevant to my Project 1 game (bare `except`, unguarded `int()`, module-scope `random.randint`, and a HIGHER/LOWER hint heuristic). For the eval harness, Claude suggested mirroring the source files into a tempdir per case so each run is isolated — I kept that pattern. I used Gemini itself (the agent's own backend) to validate the JSON shapes the investigator emits.

### One helpful AI suggestion

When I described the goal as "an agent that finds bugs," Claude pushed back on having a single LLM prompt that "finds bugs and critiques itself." It pointed out that self-critique inside one call inherits the model's anchoring bias toward its first answer, and proposed splitting the LLM step into investigator and critic with different system prompts and a retry loop between them. That changed the architecture from a single brittle call into the multi-step workflow the rubric explicitly rewards as the "Agentic Workflow Enhancement" stretch.

### One flawed AI suggestion

While building `try_function`, Claude suggested accepting argument strings from upstream LLM output and `eval()`-ing them so the agent could "probe with arbitrary args." That would have introduced an arbitrary-code-execution sink fed by free-form model output — a clear safety regression on a tool that already runs pytest in a subprocess. I rejected it and kept `try_function` strictly typed: arguments are passed positionally from the orchestrator code, never constructed from LLM text. The investigator can suggest *which* function to probe and *which categorical input* to try (e.g. "non-numeric string"), and the orchestrator picks a safe concrete value.

This is the same pattern I noticed in Phase 1 of Project 1: when I asked the AI for help with the difficulty-range bug, it initially suggested changing the max-attempts setting instead of fixing the actual range function. Both incidents reinforce the same lesson — AI suggestions need to be verified against actual behavior, and the architecture should make it easy for a human (or another AI step) to challenge the first answer.

### Limitations and biases

- **Confirmation anchoring.** Even with two role-prompted calls, the critic occasionally approves a confident-sounding finding without strong probe evidence. The retry loop catches some of these on the second pass but not all.
- **Single-file scope.** The planner currently fixes the target list at the start. Bugs that span modules won't be caught unless the user passes all relevant files explicitly.
- **Static-check coverage.** The AST smell list is small and deliberately tuned to the Project 1 game (HIGHER/LOWER heuristic, `int()` guard, `randint` at module scope). It catches the bugs in my buggy starter but misses many real-world bug categories — concurrency races, resource leaks, numerical instability, etc.
- **Stub-mode determinism.** The fallback stub recognizes the four bugs by source-content patterns, so a green eval-harness run in stub mode is *not* evidence the real LLM works on novel code. This is documented in the README and surfaced in the trace as `used_stub: true`.
- **Language bias.** Gemini's training data over-represents idiomatic Python. The agent will likely produce weaker output on heavily metaprogrammed or DSL-heavy code.

### Surprises during testing

The biggest surprise was a false positive on my fixed code on the first pass. My initial swapped-ranges detector did a substring check for `1, 100` and `1, 50` anywhere in the file — but my fixed code legitimately contains both literals (Normal returns `1, 50`, Hard returns `1, 100`). The fix was to anchor the detector on each branch's *body* by slicing the source between the `elif` statements. It was a useful reminder that the agent's reliability isn't just about prompts — it's about the precision of every helper that feeds the prompt.

The second surprise was how *similar* real Gemini runs were to each other when the system prompt enforced strict JSON. With `temperature=0.2`, two consecutive runs on the same buggy file differed only in the ordering of fields within a bug object — the set of bugs identified was identical. This was reassuring (the system is reproducible enough for a grading rubric) but also a warning sign: low diversity means low chance of catching novel bugs that diverge from the patterns the prompt names.

A third surprise: my own Project 1 game-logic tests, carried over into this project's test suite, doubled as a regression backbone. When the agent's verify step runs pytest, those tests run too — they confirm the fixed game logic still works as expected, and they would catch any accidental regression if I refactored the fixed code later.

### Misuse and prevention

A bug-hunting agent can be redirected at code the user doesn't own (open-source projects, leaked source dumps) to find vulnerabilities for malicious patching. Mitigations in this project:

- `read_file` accepts an explicit list of paths from the CLI rather than crawling directories.
- `run_tests` runs in a subprocess with a hard 60-second timeout and captures output rather than executing arbitrary commands.
- `try_function` only imports modules and calls named functions with type-checked positional args from the orchestrator — it never `eval`s strings.
- The agent prints a clear stub-mode banner at startup and tags every step with `used_stub` so it can't be confused for a "real" production scanner.

### Future improvements

- Replace the fixed target list with an iterative planner that reads imports and follows the call graph (would catch cross-module bugs).
- Add a confidence-calibration step: run the investigator twice (low and high temperature) and surface only findings agreed by both passes.
- Plug a real static analyzer (Ruff or pyflakes) into the tool layer alongside the AST smell check for broader coverage.
- Generate suggested patches as unified diffs and apply them against a copy of the file, then re-run pytest to confirm the fix doesn't regress other tests.

### Lessons carried over from Project 1

In Phase 1 of Project 1, my main takeaway was that AI-generated code can look correct at first glance but contain subtle logic errors that only show up during testing. That insight directly shaped this project: every bug finding must be backed by a live function probe (`try_function`), and the critic call exists specifically to apply the kind of skepticism I learned to apply to AI suggestions in Phase 1. The agent isn't a replacement for that skepticism — it's a structured way of automating it.
