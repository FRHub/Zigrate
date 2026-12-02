# Zigrate

Elephant-Goldfish orchestrator and Antigravity skill for migrating measured hot code to Zig (`zigrate/`), built around `zig-anything`, WASM size/memory budgets, and `rust-anything` / `fast-anything` ownership detection.

- `zigrate/` is the unified skill and CLI (`SKILL.md`, `scripts/zigrate.py`, `scripts/wasm_budget.py`, `references/`, `tests/`).
- Requires **Zig 0.17.x** (`ZIG=<path>` overrides `PATH`) and [`zig-anything`](https://github.com/Layfate/zig-anything/releases) v0.2.0 (`MIT`), plus Node or Python for the language you port. Python 3.9+ (stdlib only) runs Zigrate's scripts.
- `rust-anything` (erkamyaman) and `fast-anything` (EL4CTEO) are optional coexistence tools and not bundled.

## Install

Copy `zigrate/` to your agent skills folder (`.gemini/config/plugins/`, `.agents/skills/`, `.claude/skills/`, etc.), install [`zig-anything`](https://github.com/Layfate/zig-anything/releases) onto `PATH`, and install Zig 0.17.x (`PATH` or `ZIG=<path>`).

```bash
python zigrate/scripts/zigrate.py doctor
python zigrate/scripts/zigrate.py design --entry src/app.mjs --test "npm test"
python zigrate/scripts/zigrate.py review --agent-cmd "claude -p"
python zigrate/scripts/zigrate.py approve
python zigrate/scripts/zigrate.py execute --agent-cmd "claude -p" --commit
python zigrate/scripts/zigrate.py report
```

Use `python3` instead of `python` on Linux and macOS.

## Run regression tests

```bash
python zigrate/tests/run_tests.py            # unit tests always; integration tests skip if Zig 0.17, zig-anything, node, or git are missing
python zigrate/tests/run_tests.py -k Verdict # filter by group
```

## Capabilities & fixes
| Area | What Zigrate enforces |
|---|---|
| `--test "a && b"` | Compound shell operators run cleanly through the platform shell (including Windows quoted subcommands during `zig-anything integrate`) |
| WASM budget | Fails closed on unmeasurable limits (`--max-bytes`, `--max-gzip`, `--max-pages`, `--max-stack`); `--compare OLD NEW` tracks installer/bundle growth |
| Goldfish verdicts | Per-round `NONCE`, last-line `VERDICT: PASS\|REVISE`, `agent-cmd` empty-sandbox isolation vs attested manual provenance |
| Ownership | `>>> rust-anything:`, `>>> fast-anything:`, `.fast/state.json`, `rust-anything map --json`, and `zig-anything integrate:` markers (never plain comments) |
| Spec & attribution | Per-file CPU attribution, comment-safe JS/TS & AST Python import scanning, source-derived semantic drift notes, path redaction |
| Multi-unit & drift | Sequential integration in the same file updates `source_hashes`, persists `state.json` per unit, and `drift` fails closed if `zig-anything status --json` is unreadable |

## Known limits
Python and TypeScript ports through `zig-anything`, live-LLM end-to-end runs (tests use scripted reviewers and porters), and mixed live projects edited simultaneously by `rust-anything` and `fast-anything` remain untested. Ownership rules and CLI flags match installed `rust-anything` (`map --json`) and `fast-anything` 0.8.7 (`.fast/state.json`, `>>> fast-anything:` blocks, no `status --json`).
