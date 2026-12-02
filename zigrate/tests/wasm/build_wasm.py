#!/usr/bin/env python3
"""Reproduce WASM stack/strip/ReleaseSmall measurements, test wasm_budget.py limits, and run test_js.mjs."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def run(cmd, cwd=None, check=True):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and p.returncode != 0:
        print(f"COMMAND FAILED ({p.returncode}): {' '.join(cmd)}", file=sys.stderr)
        if p.stdout:
            print(p.stdout, file=sys.stderr)
        if p.stderr:
            print(p.stderr, file=sys.stderr)
        sys.exit(p.returncode)
    return p


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--keep-dir", help="directory to keep built .wasm files instead of a temp dir")
    args = ap.parse_args()

    here = Path(__file__).resolve().parent
    wasm_zig = here / "wasm.zig"
    lib_zig = here / "lib.zig"
    test_js = here / "test_js.mjs"
    test_py = here / "test_py.py"
    budget_py = here.parent.parent / "scripts" / "wasm_budget.py"

    zig_bin = os.environ.get("ZIG") or shutil.which("zig")
    node_bin = shutil.which("node")
    if not zig_bin:
        sys.exit("zig not found (set ZIG or put zig on PATH)")
    if not node_bin:
        sys.exit("node not found on PATH")

    tmp_ctx = None
    if args.keep_dir:
        out_dir = Path(args.keep_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
    else:
        tmp_ctx = tempfile.TemporaryDirectory(prefix="zig-wasm-test-")
        out_dir = Path(tmp_ctx.name)

    try:
        builds = {
            "default.wasm": ["-O", "ReleaseFast"],
            "fast_96k_strip.wasm": ["-O", "ReleaseFast", "-fstrip", "--stack", "98304"],
            "small_96k_strip.wasm": ["-O", "ReleaseSmall", "-fstrip", "--stack", "98304"],
            "imported_mem.wasm": ["-O", "ReleaseSmall", "-fstrip", "--stack", "98304", "--import-memory"],
        }
        for name, flags in builds.items():
            target = out_dir / name
            cmd = [
                zig_bin,
                "build-exe",
                str(wasm_zig),
                "-target",
                "wasm32-freestanding",
                "-fno-entry",
                "-rdynamic",
                *flags,
                f"-femit-bin={target}",
            ]
            run(cmd, cwd=out_dir)

        print("=== WASM size & memory comparison ===")
        cmp_res = run(
            [
                sys.executable,
                str(budget_py),
                str(out_dir / "default.wasm"),
                str(out_dir / "fast_96k_strip.wasm"),
                str(out_dir / "small_96k_strip.wasm"),
            ]
        )
        print(cmp_res.stdout.strip())

        print("\n=== Imported memory JSON check ===")
        imp_res = run([sys.executable, str(budget_py), str(out_dir / "imported_mem.wasm"), "--json"])
        imp_info = json.loads(imp_res.stdout)
        print(json.dumps(imp_info, indent=2))
        assert imp_info["mem_imported"] is True, f"expected mem_imported=True, got {imp_info}"
        assert imp_info["mem_pages"] is not None, f"expected non-null mem_pages, got {imp_info}"
        assert len(imp_info["sha256"]) == 64, f"expected 64-char sha256, got {imp_info['sha256']}"

        print("\n=== Budget limit gate checks ===")
        small_path = str(out_dir / "small_96k_strip.wasm")
        ok_res = run(
            [
                sys.executable,
                str(budget_py),
                small_path,
                "--max-bytes",
                "2048",
                "--max-pages",
                "45",
                "--max-stack",
                "98304",
            ]
        )
        print("Pass check (exit 0):", ok_res.stdout.strip())

        fail_res = run([sys.executable, str(budget_py), small_path, "--max-bytes", "100"], check=False)
        assert fail_res.returncode == 1, f"expected exit 1 on tight budget, got {fail_res.returncode}"
        print("Fail check (exit 1):", fail_res.stderr.strip())

        print("\n=== Node differential + bench check (small_96k_strip.wasm) ===")
        js_dir = out_dir / "js_run"
        (js_dir / "native").mkdir(parents=True, exist_ok=True)
        shutil.copy2(out_dir / "small_96k_strip.wasm", js_dir / "native" / "wasm.wasm")
        shutil.copy2(test_js, js_dir / "test_js.mjs")
        js_res = run([node_bin, "test_js.mjs"], cwd=js_dir)
        print(js_res.stdout.strip())
        assert js_res.stdout.count("mismatches=0") == 3, f"unexpected JS test output:\n{js_res.stdout}"

        print("\n=== Python C-ABI differential + batch check (lib.zig) ===")
        lib_name = {"win32": "lib.dll", "darwin": "liblib.dylib"}.get(sys.platform, "liblib.so")
        run([zig_bin, "build-lib", str(lib_zig), "-dynamic", "-lc", "-O", "ReleaseFast",
             f"-femit-bin={js_dir / 'native' / lib_name}"], cwd=out_dir)
        shutil.copy2(test_py, js_dir / "test_py.py")
        py_res = run([sys.executable, "test_py.py"], cwd=js_dir)
        print(py_res.stdout.strip())
        assert "mismatches=0" in py_res.stdout and "mismatches = 0" in py_res.stdout and "batch correct=True" in py_res.stdout, py_res.stdout
        print("\nALL WASM BUDGET & DIFFERENTIAL CHECKS PASSED")
    finally:
        if tmp_ctx is not None:
            tmp_ctx.cleanup()


if __name__ == "__main__":
    main()
