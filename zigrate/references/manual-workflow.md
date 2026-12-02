# Manual workflow (no zig-anything, or a language or ABI it does not cover)

Use the same gates as the main loop; only the mechanics differ.

## Bridge choice
| Source | Path |
|---|---|
| Node / Bun / TypeScript | WASM (`wasm32-freestanding`, no libc, no allocator needed) for portability; N-API addon (`zapi`, `node-api-zig`) when WASM is too slow or needs threads or files |
| Browser | WASM |
| Python | C-ABI shared library (`export fn`) via `ctypes` / `cffi` |
| Go / Rust / C / C++ / others | C ABI, static link |
Ship a fallback to the original and select it at load time (try native, catch, original).

## Port rules (each one broke something in testing)
- **libc:** `std.heap.c_allocator` needs `-lc`. Prefer caller-provided scratch buffers, `FixedBufferAllocator` or an arena. WASM freestanding has no libc.
- **Signedness across WASM:** `u32` results reach JavaScript as signed i32. Always `>>> 0` in the wrapper, and test values with the top bit set.
- **Strings:** Python `str` = code points, JS = UTF-16 units, Zig = bytes. Feeding UTF-8 bytes to a character-based algorithm gave 991 of 1000 wrong results on Unicode input. Pass UTF-32 (Python) or `Uint16Array` (JS), or make the Zig code generic over the element type.
- **Wrapping math:** `+%`, `*%`; JS needs `Math.imul`; Python ints are unbounded.
- **Floats:** allow an explicit tolerance only where the original is not bit-exact; document it.
- **Errors:** never let Zig errors cross the C ABI; return codes and map them in the wrapper.
- **Memory:** free on the side that allocated; use `std.testing.allocator` in Zig tests.
- **Boundary cost:** batch. Pack many items into one buffer plus an offsets array. Per-item calls cut a 47x Python speedup to 12x.
- Keep the wrapper API identical to the original so no caller changes.

## Gates
Differential tests (empty, 1 element, huge, Unicode, top-bit, negative, NaN/Infinity, 2000+ seeded random cases, then a fresh seed), the existing test suite, a benchmark (large and tiny payloads, median of 5, bridge included), Debug, ReleaseSafe and ReleaseFast builds, artifact size via `scripts/wasm_budget.py`. Reject under about 1.3x. A runnable example of all of this is `tests/wasm/build_wasm.py` with `tests/wasm/test_py.py` and `tests/wasm/test_js.mjs`.
