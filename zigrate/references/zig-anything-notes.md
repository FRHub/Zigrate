# zig-anything v0.2.0: behavior verified in testing

- Requires Zig 0.17.x (`ZIG=<path>` overrides PATH; confirmed in its source and by running it).
- Workflow: `scan`, `plan --json`, `profile <script> --json`, `init <file> <fn>`, `record <unit>` (`--effects`, `--sandbox`, fuzz options), `diff`, `gate` (exit 0 = faithful), `bench [--json]`, `bridge`, `integrate <unit> -- <test argv>`, `integrate --rollback <unit>`, `status [--json]`.
- `plan --json` lists steps with `function, file, line, readiness, notes`; `profile --json` lists `functions[].self_ns` and the total. The profiler prints warnings (for example when the script exits non-zero) on stderr while stdout still carries the JSON: never merge the two streams before parsing.
- `bench --json` includes `speedup` (per call), `process_speedup` (end to end) and `port_ns_per_call`. `bench` refuses to run on an integrated unit: roll back first.
- `status --json` lists units with `name, state, matched, compared, speedup, integrated`.
- ABI: string parameters arrive as UTF-8 `[]const u8`. A JavaScript port must compare UTF-16 code units: `std.unicode.utf8ToUtf16LeAlloc(allocator, s)`. A `[]const u16` parameter fails with `TypeMismatch`. Python ports need code points (the Python path is untested here). An `std.mem.Allocator` parameter is a per-call arena. Return an error to match a recorded throw.
- `integrate` imports the bridge, keeps `<fn>__original`, replays all cases through the rewritten file, runs your tests, and restores the file byte for byte on any failure. Rollback was byte-clean.
- Measured example (Levenshtein, 117 cases): 4.4x per call, 43.9x end to end.
