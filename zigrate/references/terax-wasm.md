# What Terax 0.9.0 actually did (crynta/terax-ai)

Terax stayed a Tauri 2 + Rust + React app. Version 0.9.0 **added** one Zig subsystem: Ghostty's terminal core compiled to WebAssembly behind a WebGPU renderer. It was not a Rust-to-Zig migration.

## Size: it grew
Windows x64 installers (measured from the GitHub release assets): 0.8.6 = 4,335,936 B (4.14 MiB), 0.9.0 = 5,058,184 B (4.82 MiB), +16.7%. Two WASM builds (SIMD and scalar, about 756 KB each per the upstream notes) are a plausible cause. The gain was runtime, not download size (macOS figures from Terax's own pull request: idle CPU 3.1% -> 0.24%, memory after 40 tab switches 726 -> 218 MiB, divider drag 43 -> 91 fps).

## Rules to reuse
1. Port a stateful hot subsystem, not only leaf functions, when parsing, state or layout dominates.
2. Fix architecture before language: one canvas per window, no reallocation per resize, one transport poll per window, lazy loading.
3. Compile the WASM module once and instantiate it per unit of state (per terminal or session), so closing it returns its memory.
4. Tune the WASM shadow stack (1 MiB -> 96 KiB, `exe.stack_size`), place it first so overflow traps, soak-test worst-case depth and keep a canary. My test: `--stack 98304` cut initial memory from 55 to 41 pages (-896 KiB) with identical results.
5. Strip and size-optimize: `.strip = optimize != .Debug`, `entry = .disabled`, `rdynamic = true`. My test: 8,035 B -> 970 B (ReleaseFast + strip) -> 460 B (ReleaseSmall + strip), 0 mismatches.
6. Ship SIMD and scalar variants behind a capability check and count both in the size budget.
7. Make the boundary data-oriented: fixed-size records, exact dirty tracking, read straight from WASM memory, intern strings inside Zig, no per-item JavaScript calls.
8. Bound everything: scrollback caps, reply queues, page-based allocation.
9. Pin the upstream commit and record artifact size and SHA-256; say plainly when an update is not a performance win.
10. Enforce budgets in tests so regressions fail CI. Here: `ZIGRATE budget` (WASM limits, fail closed) and `ZIGRATE budget --compare OLD NEW --max-growth-pct P` (installers).
11. A JS engine may give fast memory to only a limited number of WASM instances (JavaScriptCore, about 8). Measure on every target OS, not on one machine.
