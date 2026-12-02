# Coexisting with rust-anything and fast-anything

## Facts (verified unless marked)
| Tool | How it changes your source | Kill switch | Source |
|---|---|---|---|
| rust-anything | Inserts ONE marked block per file: `// >>> rust-anything: <crate> is on. ...` to `// <<< rust-anything: <crate>`; inside, `name = <var>.name` assignments rebind each ported function. The original function is NOT renamed. | `RUST_ANYTHING_MODE=old\|shadow\|new`, `RUST_ANYTHING_UNIT_<NAME>=original`, `rust-anything disable <path>` removes the block | rust-anything `enable.rs` (3.4 to 5.0) |
| fast-anything | Stores ports in `.fast/state.json` (`ports.<id>.{file, func, enabled}`); Node/Python guard with `FAST_ANYTHING_DISABLE`, native/JVM/CLR targets wrap with `>>> fast-anything: <id> >>>` / `<<< fast-anything: <id> <<<` blocks. (`status` has no `--json` flag in 0.8.7.) | `FAST_ANYTHING_DISABLE=1` | fast-anything 0.8.7 `state.rs`, `backend.rs`, `status --help` |
| zig-anything | `integrate` rewrites the import to the bridge, renames the original to `<fn>__original`, adds a `// zig-anything integrate:` comment; `integrate --rollback` restores byte for byte. | `ZIG_ANYTHING_BRIDGE=wasm` forces the WASM bridge; roll back to disable | observed in testing |

rust-anything also handles TypeScript/JavaScript, Python, C, Go, Ruby, Java, Kotlin, PHP and C#; zig-anything handles JavaScript, TypeScript and Python. For Go, Ruby, Java, Kotlin, PHP, C#, C and PowerShell the tool lists the file as "routable to rust-anything" and Zig only via the manual C-ABI path.

## Rules
1. **One owner per function.** `ZIGRATE design` writes the owner map; `ZIGRATE report` prints it. Never integrate a function owned by a Rust tool.
2. **Predicted conflict (untested, no Rust toolchain here):** the rust-anything block assigns `name = var.name` at the end of the file. If zig-anything has turned `name` into an imported binding, that assignment targets an import and fails at load time. Another reason for rule 1.
3. **Detection:** real markers only (never a plain mention in a comment), plus each tool's own status output when installed. A function-level owner blocks that function; a file-level owner (fast-anything's env token, a rust block with no parsable names) blocks the whole file, which is conservative on purpose.
4. **Pick by fit:** Rust when you need crates, rayon-style parallelism or PyO3/napi-rs ecosystems; Zig for small dependency-free ports, tiny artifacts, cross-compilation and WASM. If the user asked for Zig, suggest Rust only for a function that cannot sensibly be ported.
5. **Directories:** `zig-port/` (zig-anything), `rust/` and `.fast/` belong to the other tools; never edit them. `zig-port/`, `rust/` at the repo root, `node_modules` and `.zigrate/` are skipped by the scanner.
6. **Order:** integrate one unit at a time, run the project tests after each, one commit per unit so each rollback is a clean `git revert`.
7. **Calls between ports** go through the original's public function, never by linking one port to another.
8. **Always test the all-off path:** run the tests with `RUST_ANYTHING_MODE=old`, `FAST_ANYTHING_DISABLE=1` and the Zig bridge rolled back (originals only).
9. Separate caches (`target`, Zig cache), no PATH shims that make `zig` or `cargo` point at something else, consistent `.gitignore` for generated directories.
