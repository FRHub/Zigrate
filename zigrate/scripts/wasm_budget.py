#!/usr/bin/env python3
"""wasm_budget: size, gzip, initial memory, shadow-stack top, exports and SHA-256 of .wasm files,
with budget gates that FAIL CLOSED (a limit that cannot be measured is a violation, not a pass).

Usage:
  wasm_budget.py a.wasm [b.wasm ...] [--max-bytes N] [--max-gzip N] [--max-pages N] [--max-stack N] [--json]
  wasm_budget.py --compare OLD NEW [--max-growth-pct P]     # any two files, e.g. installers

Exit codes: 0 pass, 1 budget violation or unmeasurable limit, 2 usage / invalid input.
Python 3.9+, stdlib only.
"""
import argparse
import gzip
import hashlib
import json
import sys
from pathlib import Path


def leb(b, i):
    r = s = 0
    while True:
        x = b[i]
        i += 1
        r |= (x & 0x7F) << s
        s += 7
        if not (x & 0x80):
            return r, i


def sleb(b, i):
    r = s = 0
    while True:
        x = b[i]
        i += 1
        r |= (x & 0x7F) << s
        s += 7
        if not (x & 0x80):
            if x & 0x40:
                r -= 1 << s
            return r, i


def parse(path):
    """Parse WebAssembly metadata. Raises ValueError for non-wasm input.

    mem_pages: initial pages (0 when the module declares and imports no memory).
    stack_bytes: init value of the first mutable i32 global (the LLVM shadow-stack pointer);
                 equals the stack size only for stack-first layouts. None when not detectable.
    """
    b = Path(path).read_bytes()
    if len(b) < 8 or b[:4] != b"\0asm":
        raise ValueError(f"{path}: not a valid WebAssembly binary")
    info = {"path": str(path), "size": len(b), "gzip": len(gzip.compress(b, 9)),
            "sha256": hashlib.sha256(b).hexdigest(), "mem_pages": None, "mem_imported": False,
            "stack_bytes": None, "exports": 0}
    i = 8
    try:
        while i < len(b):
            sid = b[i]
            n, j = leb(b, i + 1)
            end = j + n
            if end > len(b):
                raise ValueError("truncated section")
            if sid == 2:  # imports
                cnt, k = leb(b, j)
                for _ in range(cnt):
                    mlen, k = leb(b, k)
                    k += mlen
                    flen, k = leb(b, k)
                    k += flen
                    kind = b[k]
                    k += 1
                    if kind == 0x00:
                        _, k = leb(b, k)
                    elif kind == 0x01:
                        k += 1
                        flags, k = leb(b, k)
                        _, k = leb(b, k)
                        if flags & 1:
                            _, k = leb(b, k)
                    elif kind == 0x02:
                        flags, k = leb(b, k)
                        mn, k = leb(b, k)
                        if flags & 1:
                            _, k = leb(b, k)
                        info["mem_pages"], info["mem_imported"] = mn, True
                    elif kind == 0x03:
                        k += 2
                    elif kind == 0x04:
                        k += 1
                        _, k = leb(b, k)
                    else:
                        break
            elif sid == 5:  # memory
                cnt, k = leb(b, j)
                if cnt > 0 and k < end:
                    flags, k = leb(b, k)
                    info["mem_pages"], k = leb(b, k)
                    info["mem_imported"] = False
            elif sid == 6:  # globals
                cnt, k = leb(b, j)
                if cnt > 0 and k + 2 < end and b[k] == 0x7F and b[k + 1] == 0x01 and b[k + 2] == 0x41:
                    info["stack_bytes"], _ = sleb(b, k + 3)
            elif sid == 7:
                info["exports"], _ = leb(b, j)
            i = end
    except (IndexError, ValueError) as exc:
        raise ValueError(f"{path}: malformed WebAssembly ({exc})")
    if info["mem_pages"] is None:
        info["mem_pages"] = 0  # fully parsed: no memory declared or imported
    return info


def check_budget(info, max_bytes=None, max_gzip=None, max_pages=None, max_stack=None):
    """Violations for a parsed module. A requested limit that cannot be measured is a violation."""
    v = []
    if max_bytes is not None and info["size"] > max_bytes:
        v.append(f"size {info['size']} B > max {max_bytes} B")
    if max_gzip is not None and info["gzip"] > max_gzip:
        v.append(f"gzip {info['gzip']} B > max {max_gzip} B")
    if max_pages is not None and info["mem_pages"] > max_pages:
        v.append(f"initial memory {info['mem_pages']} pages > max {max_pages} pages")
    if max_stack is not None:
        if info["stack_bytes"] is None:
            v.append(f"cannot measure stack top (no mutable i32 stack-pointer global) but --max-stack {max_stack} was requested")
        elif info["stack_bytes"] > max_stack:
            v.append(f"stack top {info['stack_bytes']} B > max {max_stack} B")
    return v


def compare_sizes(old, new, max_growth_pct=None):
    """Compare the byte sizes of two files (installers, bundles, wasm). Returns (info, violations)."""
    o, n = Path(old).stat().st_size, Path(new).stat().st_size
    pct = (n - o) * 100.0 / o if o else float("inf")
    info = {"old": str(old), "new": str(new), "old_bytes": o, "new_bytes": n, "delta_bytes": n - o, "delta_pct": pct}
    v = []
    if max_growth_pct is not None and pct > max_growth_pct:
        v.append(f"growth {pct:+.1f}% > max {max_growth_pct:+.1f}% ({o} -> {n} B)")
    return info, v


def run(files, max_bytes=None, max_gzip=None, max_pages=None, max_stack=None, as_json=False, out=None, err=None):
    out, err = out or sys.stdout, err or sys.stderr
    results, failed, base = [], False, None
    for p in files:
        try:
            r = parse(p)
        except (OSError, ValueError) as exc:
            print(f"ERROR: {exc}", file=err)
            return 2
        r["violations"] = check_budget(r, max_bytes, max_gzip, max_pages, max_stack)
        results.append(r)
        failed = failed or bool(r["violations"])
        if not as_json:
            mem = f"{r['mem_pages']} pages ({r['mem_pages'] * 64} KiB)" + (" (imported)" if r["mem_imported"] else "")
            stack = f"{r['stack_bytes']} B (= stack size when stack-first)" if r["stack_bytes"] is not None else "unknown"
            delta = f"  ({r['size'] - base['size']:+d} B vs first, gzip {r['gzip'] - base['gzip']:+d})" if base else ""
            print(f"{p}: {r['size']} B, gzip {r['gzip']} B, initial memory {mem}, stack top {stack}, "
                  f"exports {r['exports']}, sha256 {r['sha256']}{delta}", file=out)
        for msg in r["violations"]:
            print(f"BUDGET FAIL ({p}): {msg}", file=err)
        base = base or r
    if as_json:
        print(json.dumps(results if len(results) > 1 else results[0], indent=2), file=out)
    return 1 if failed else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*", help=".wasm files (later files are compared with the first)")
    ap.add_argument("--max-bytes", type=int)
    ap.add_argument("--max-gzip", type=int)
    ap.add_argument("--max-pages", type=int, help="max initial memory pages (64 KiB each)")
    ap.add_argument("--max-stack", type=int, help="max shadow-stack top in bytes")
    ap.add_argument("--compare", nargs=2, metavar=("OLD", "NEW"), help="compare sizes of two files (installers, bundles)")
    ap.add_argument("--max-growth-pct", type=float, help="with --compare: fail when NEW is larger than OLD by more than P percent")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.compare:
        try:
            info, v = compare_sizes(a.compare[0], a.compare[1], a.max_growth_pct)
        except OSError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        if a.json:
            info["violations"] = v
            print(json.dumps(info, indent=2))
        else:
            print(f"{info['old_bytes']} B -> {info['new_bytes']} B ({info['delta_bytes']:+d} B, {info['delta_pct']:+.1f}%)")
        for msg in v:
            print(f"BUDGET FAIL: {msg}", file=sys.stderr)
        return 1 if v else 0
    if not a.files:
        ap.error("give at least one .wasm file or --compare OLD NEW")
    return run(a.files, a.max_bytes, a.max_gzip, a.max_pages, a.max_stack, a.json)


if __name__ == "__main__":
    sys.exit(main())
