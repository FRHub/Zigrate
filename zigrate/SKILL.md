---
name: zigrate
description: Safely migrate hot code in an existing app (TypeScript, JavaScript, Node, Bun, Python, or any backend) to Zig with Zigrate and make it measurably faster. Surveys and profiles the repo, decides per function what to port, drafts a migration spec, has fresh-context Goldfish reviewers challenge it, then ports one function at a time with zig-anything under differential, benchmark, WASM size and rollback gates, never touching functions owned by rust-anything or fast-anything. Use whenever the user mentions Zigrate, Zig, migrating or rewriting code to Zig, speeding up slow functions or hot paths, native addons, WASM modules, Rust-versus-Zig porting, or reducing app size or memory with Zig, even if they never say "profile" or "spec".
---

# Zigrate: Elephant designs, Goldfish reviews, tools execute

One skill, one workflow, one ledger (`.zigrate/` in the target repo). Never rewrite a whole app: port measured hotspots one function at a time, keep `<fn>__original` until the port proves itself, and never fight another tool over the same function. A rejected port is a valid result.

`ZIGRATE` below means `python <this skill's folder>/scripts/zigrate.py` (`python` on Windows, `python3` elsewhere). Python 3.9+, stdlib only.

## 0. Preflight
1. `ZIGRATE doctor`. zig-anything v0.2.0 needs **Zig 0.17.x** (put it on PATH or set `ZIG=<path to zig>`). zig-anything binaries: https://github.com/Layfate/zig-anything/releases (also included in the offline zip bundle). No Zig? `pip install ziglang` provides `python -m ziglang`.
2. Load a Zig language skill (for example `zigcc/skills`). Zig's stdlib changes between releases: on "no member named" errors read the installed stdlib (`zig env` shows `std_dir`), never guess from memory.
3. Clean git tree and a feature branch. `execute` refuses uncommitted changes to tracked files.
4. Know the app's test command and a workload script that exercises it (`--entry`). No tests? Record the original's behavior first (`zig-anything record` does this per function).

## 1. The loop
```
ZIGRATE design --entry src/app.mjs --test "npm test && node src/app.mjs" --max-wasm-bytes 600000 --max-wasm-pages 100
ZIGRATE review --profile full --agent-cmd "claude -p"      # or run each stage yourself, see below
ZIGRATE resolve                                            # worksheet for non-PASS stages
ZIGRATE approve                                            # needs every stage PASS on the unchanged spec
ZIGRATE execute --agent-cmd "claude -p" --commit           # one unit at a time, one commit per unit
ZIGRATE drift ; ZIGRATE report                             # live-state check, then the ledger
```
- **Elephant** = you, with the user's goals. Read `.zigrate/MIGRATION_SPEC.md`, fix wrong decisions by editing it with reasons.
- **Goldfish** = a FRESH context that gets only the spec and the referenced files, never chat history. `review --agent-cmd` runs each stage in a separate process in an **empty sandbox directory**. Without it, give each `.zigrate/reviews/<stage>.prompt.md` to a fresh subagent (Antigravity, Claude Code and Codex all support this; with Google's EGM plugin the stage agents are `egm-zoom-out`, `egm-comprehension`, `egm-design`, `egm-codebase-details`, `egm-implementation-readiness`), save its answer and run `ZIGRATE verdict <stage> <file> --reviewer <agent>`. A verdict counts only if the answer contains this round's `NONCE:` line and its **last** line is `VERDICT: PASS|REVISE`. Verdicts recorded this way are labelled "manual": isolation is attested by the caller, not verified by the tool. If you cannot create a fresh context, STOP and ask the user for `approve --human`.
- Profiles: `full` = five EGM-style passes (zoom-out, comprehension, critique, final zoom-out, readiness); `lite` = comprehension, critique, readiness (fine for a one-function spec).
- Do not argue with a Goldfish: fix the document. After 2 rounds escalate the remaining trade-offs to the user.
- Approval is bound to the spec's SHA-256 and to the files it references. Edit the spec after approval and `execute` refuses.

## 2. What the tool decides
Port a function only if zig-anything reports it `ready`, it is not async, variadic or side-effecting, its file has no third-party imports (Node built-ins and `@/` aliases are not third-party), it is not owned by another tool, and it takes at least 5% of the profiled CPU. Everything else is `skip` (with the reason) or `defer` (no profile). Per-function drift notes (UTF-16 versus UTF-8 versus code points, integer wrapping, floats) are derived from the function's own source and written into the spec. Skip I/O-bound, stateful and already compiled code (numba, Cython, native addons). If a loop calls the hot leaf, port the loop (batch) instead.

## 3. One owner per function
Each function is owned by one of `original | rust-anything | fast-anything | zig-anything`. `design` detects owners from real markers (a `>>> rust-anything:` block, the `zig-anything integrate:` marker plus `<fn>__original`, `>>> fast-anything:` blocks or `FAST_ANYTHING_DISABLE` in code) and from `.fast/state.json` or `rust-anything map --json`; plain mentions in comments are not ownership. `execute` re-checks right before editing a file. Never integrate a function another tool owns: roll that tool back first, then re-plan. Details, kill switches, language routing and the Rust-versus-Zig choice: `references/rust-coexistence.md`.

## 4. Definition of done (per unit, all required)
1. `diff` N/N and `gate` exit 0 (zig-anything records edge, Unicode, long and seeded random cases).
2. `bench --json`: per-call speedup >= 1.3x and end-to-end >= 1.0x. A port that matches every case but is slower is rejected.
3. WASM budget via `ZIGRATE budget <wasm> --max-bytes N --max-pages N --max-stack N`. Limits **fail closed**: a limit that cannot be measured is a failure. Record installer or bundle growth too: `ZIGRATE budget --compare OLD NEW --max-growth-pct P`.
4. `integrate` with the project's tests (shell operators such as `&&` are supported), then the same tests again with `ZIG_ANYTHING_BRIDGE=wasm`; any failure rolls back byte for byte.
5. One commit per unit (`--commit`), `drift` clean, `report` written.
Final status is `DONE`, `DONE_WITH_CONCERNS` (list them) or `BLOCKED` (say what is needed). Do not claim a speedup you did not measure with these commands.

## 5. Other paths
- zig-anything verified behavior (ABI, bridge, integrate, bench JSON, env): `references/zig-anything-notes.md`.
- No zig-anything, a language it cannot parse, or a C-ABI target: `references/manual-workflow.md`.
- A hot stateful subsystem, WASM size/memory tuning, and what Terax 0.9.0 actually did: `references/terax-wasm.md`.
- Budget and attribution helpers: `scripts/wasm_budget.py`. Regression tests for this skill: `python tests/run_tests.py`.

## 6. Known limits (say so when relevant)
Tested end to end on JavaScript with zig-anything v0.2.0 on Linux and Windows; Python and TypeScript ports through zig-anything, live-LLM end-to-end runs (tests use scripted reviewers and a scripted porter), and mixed live projects edited simultaneously by rust-anything and fast-anything remain untested. Ownership rules match installed `rust-anything` (`map --json`) and `fast-anything` 0.8.7 (`.fast/state.json`, `>>> fast-anything:` blocks, `FAST_ANYTHING_DISABLE`).
