#!/usr/bin/env python3
"""Regression tests for Zigrate (stdlib unittest, Python 3.9+).

    python tests/run_tests.py            # everything (integration tests skip when tools are missing)
    python tests/run_tests.py -k Verdict # one group

Integration tests need: Zig 0.17.x (PATH or ZIG), zig-anything, node, git.
Every test class names the v1 bug it guards against (BUG n).
"""
import contextlib, importlib.util, io, json, os, re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
BUNDLE = SKILL.parent
SCRIPTS = SKILL / "scripts"
FIX = HERE / "fixtures"
PY = sys.executable


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


z = load_module(SCRIPTS / "zigrate.py", "zigrate")
wb = load_module(SCRIPTS / "wasm_budget.py", "wasm_budget")


@contextlib.contextmanager
def quiet():
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        yield buf


def tools_ok():
    _, _, zig_ok, _ = z.zig_info()
    return bool(zig_ok and shutil.which("zig-anything") and shutil.which("node") and shutil.which("git"))


def zigrate_cli(root, *args, **kw):
    return subprocess.run([PY, str(SCRIPTS / "zigrate.py"), "--root", str(root), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", **kw)


def git(root, *args):
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace")


def make_project(tmp, src_dir=None):
    root = Path(tmp) / "proj"
    shutil.copytree(src_dir or (FIX / "project"), root)
    git(root, "init", "-q")
    git(root, "config", "user.email", "t@example.com")
    git(root, "config", "user.name", "t")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "base")
    return root


def fake_survey(**kw):
    sv = {"languages": {"javascript": 2}, "tools": {t: False for t in z.TOOLS}, "zig_bin": None, "zig_version": "0.17.1", "zig_ok": True,
          "zig_std_dir": "/home/alice/.cache/zig/lib/std", "files": ["src/app.mjs"], "owners": {}, "third_party_imports": {}, "alias_imports": {},
          "existing_units": {"zig": [], "rust": []}, "routable_to_rust_anything": [], "unsupported_languages": []}
    sv.update(kw)
    return sv


def row(fn, file="src/a.mjs", line=1, order=1, hot=30.0, target="zig", conf="high", reason="hot"):
    return {"function": fn, "file": file, "line": line, "order": order, "hot_percent": hot, "target": target, "confidence": conf, "reason": reason}


def spec_ctx(rows, **kw):
    ctx = {"survey": fake_survey(), "rows": rows, "entry": "src/app.mjs", "test": "node src/app.mjs", "wasm_budget": {}, "refs": ["src/a.mjs"],
           "notes": {}, "warnings": []}
    ctx.update(kw)
    return ctx


def spec_project(tmp, rows=None):
    root = Path(tmp) / "specproj"
    (root / z.D).mkdir(parents=True)
    (root / "src").mkdir()
    (root / "src" / "a.mjs").write_text("export function f(a) { return a + 1; }\n")
    (root / z.D / "MIGRATION_SPEC.md").write_text(z.render_spec(spec_ctx(rows or [row("f")])), encoding="utf-8")
    return root


def review_ns(root, agent_cmd=None, profile="lite"):
    import argparse as ap
    return ap.Namespace(root=str(root), agent_cmd=agent_cmd, profile=profile)


def agent(name):
    return f'"{PY}" "{FIX / name}"'


def sleb(n):
    out = []
    while True:
        b = n & 0x7F
        n >>= 7
        if (n == 0 and not b & 0x40) or (n == -1 and b & 0x40):
            out.append(b)
            return bytes(out)
        out.append(b | 0x80)


def wasm_bytes(pages=None, stack=None):
    b = b"\0asm\x01\x00\x00\x00"
    if pages is not None:
        sec = bytes([1, 0, pages])
        b += bytes([5, len(sec)]) + sec
    if stack is not None:
        g = bytes([1, 0x7F, 0x01, 0x41]) + sleb(stack) + bytes([0x0B])
        b += bytes([6, len(g)]) + g
    return b


# ===================================================================== BUG 1
class TestShellOperators(unittest.TestCase):
    """BUG 1: `--test "a && b"` used to run `a` with '&&' as an argument and return 0 (silent false verification)."""

    def test_compound_commands_use_the_platform_shell(self):
        argv = z.to_argv("echo a && echo b")
        self.assertIn(argv[0], ("sh", "cmd"))
        self.assertEqual(argv[-1], "echo a && echo b")

    def test_plain_commands_are_not_shell_wrapped(self):
        self.assertEqual(z.to_argv("node src/app.mjs"), ["node", "src/app.mjs"])

    def test_second_command_failure_fails_the_whole_test_command(self):
        with tempfile.TemporaryDirectory() as t:
            Path(t, "ok.py").write_text("pass\n")
            Path(t, "fail.py").write_text("import sys; sys.exit(3)\n")
            code, _, _ = z.run(f'"{PY}" ok.py && "{PY}" fail.py', t)
            self.assertNotEqual(code, 0)

    def test_second_command_actually_runs(self):
        with tempfile.TemporaryDirectory() as t:
            Path(t, "ok.py").write_text("pass\n")
            Path(t, "mark.py").write_text("open('marker.txt','w').write('ran')\n")
            code, _, _ = z.run(f'"{PY}" ok.py && "{PY}" mark.py', t)
            self.assertEqual(code, 0)
            self.assertTrue(Path(t, "marker.txt").exists())


# ===================================================================== BUG 2
class TestWasmBudgetFailsClosed(unittest.TestCase):
    """BUG 2: a limit that could not be measured used to PASS."""

    def write(self, t, name, data):
        p = Path(t, name)
        p.write_bytes(data)
        return str(p)

    def test_unmeasurable_stack_limit_fails(self):
        with tempfile.TemporaryDirectory() as t, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(wb.run([self.write(t, "e.wasm", wasm_bytes())], max_stack=1, out=io.StringIO()), 1)

    def test_module_without_memory_measures_zero_pages(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(wb.run([self.write(t, "e.wasm", wasm_bytes())], max_pages=1, out=io.StringIO()), 0)

    def test_stack_over_limit_fails_and_under_limit_passes(self):
        with tempfile.TemporaryDirectory() as t, contextlib.redirect_stderr(io.StringIO()):
            p = self.write(t, "s.wasm", wasm_bytes(pages=3, stack=1024))
            self.assertEqual(wb.parse(p)["stack_bytes"], 1024)
            self.assertEqual(wb.run([p], max_stack=512, out=io.StringIO()), 1)
            self.assertEqual(wb.run([p], max_stack=2048, out=io.StringIO()), 0)

    def test_memory_pages_limit(self):
        with tempfile.TemporaryDirectory() as t, contextlib.redirect_stderr(io.StringIO()):
            p = self.write(t, "m.wasm", wasm_bytes(pages=3, stack=1024))
            self.assertEqual(wb.parse(p)["mem_pages"], 3)
            self.assertEqual(wb.run([p], max_pages=2, out=io.StringIO()), 1)
            self.assertEqual(wb.run([p], max_pages=3, out=io.StringIO()), 0)

    def test_memory_without_stack_global_cannot_satisfy_stack_limit(self):
        with tempfile.TemporaryDirectory() as t, contextlib.redirect_stderr(io.StringIO()):
            p = self.write(t, "m.wasm", wasm_bytes(pages=1))
            self.assertEqual(wb.run([p], max_stack=65536, out=io.StringIO()), 1)

    def test_invalid_wasm_is_a_usage_error_not_a_traceback(self):
        with tempfile.TemporaryDirectory() as t, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(wb.run([self.write(t, "x.wasm", b"not wasm at all")], max_bytes=10, out=io.StringIO()), 2)

    def test_installer_growth_compare(self):
        with tempfile.TemporaryDirectory() as t, contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            old, new = self.write(t, "old.bin", b"x" * 100), self.write(t, "new.bin", b"x" * 120)
            self.assertEqual(wb.main(["--compare", old, new, "--max-growth-pct", "10"]), 1)
            self.assertEqual(wb.main(["--compare", old, new, "--max-growth-pct", "30"]), 0)

    def test_cli_exit_codes_through_zigrate_budget(self):
        with tempfile.TemporaryDirectory() as t:
            p = self.write(t, "e.wasm", wasm_bytes())
            self.assertEqual(zigrate_cli(t, "budget", p, "--max-stack", "1").returncode, 1)
            self.assertEqual(zigrate_cli(t, "budget", p, "--max-pages", "1").returncode, 0)


# ===================================================================== BUG 3
class TestVerdictIntegrity(unittest.TestCase):
    """BUG 3: any file was accepted as a PASS; the last `VERDICT:` anywhere won; reviewers ran inside the repo."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = spec_project(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def start(self, **kw):
        with quiet():
            z.cmd_review(review_ns(self.root, **kw))
        return z.load(self.root)

    def verdict(self, stage, text, reviewer="t"):
        import argparse as ap
        f = Path(self.tmp.name, "out.md")
        f.write_text(text, encoding="utf-8")
        with quiet():
            z.cmd_verdict(ap.Namespace(root=str(self.root), stage=stage, output=str(f), reviewer=reviewer))

    def approve(self, human=False):
        import argparse as ap
        with quiet():
            z.cmd_approve(ap.Namespace(root=str(self.root), human=human))

    def test_fabricated_pass_without_nonce_is_rejected(self):
        self.start()
        with self.assertRaises(SystemExit) as cm:
            self.verdict("2-comprehension", "I reviewed nothing.\nVERDICT: PASS\n")
        self.assertIn("NONCE", str(cm.exception.code))
        self.assertEqual(z.load(self.root)["reviews"]["2-comprehension"], "ERROR")

    def test_verdict_must_be_the_last_non_empty_line(self):
        st = self.start()
        n = st["review_nonces"]["3-critique"]["nonce"]
        with self.assertRaises(SystemExit):
            self.verdict("3-critique", f"NONCE: {n}\nBlocker found.\nVERDICT: REVISE\n(Reminder: the required line is `VERDICT: PASS` if clean.)\n")
        self.assertEqual(z.load(self.root)["reviews"]["3-critique"], "ERROR")

    def test_valid_answer_is_recorded_as_manual(self):
        st = self.start()
        n = st["review_nonces"]["2-comprehension"]["nonce"]
        self.verdict("2-comprehension", f"## Findings\nnone\nNONCE: {n}\n**VERDICT: PASS**\n", reviewer="egm-comprehension")
        s = z.load(self.root)
        self.assertEqual(s["reviews"]["2-comprehension"], "PASS")
        self.assertEqual(s["review_meta"]["2-comprehension"]["source"], "manual")

    def test_stale_nonce_from_an_earlier_round_is_rejected(self):
        old = self.start()["review_nonces"]["2-comprehension"]["nonce"]
        self.start()
        with self.assertRaises(SystemExit):
            self.verdict("2-comprehension", f"NONCE: {old}\nVERDICT: PASS\n")

    def test_manual_approval_is_labelled_unverified(self):
        st = self.start()
        for stage, info in st["review_nonces"].items():
            self.verdict(stage, f"NONCE: {info['nonce']}\nVERDICT: PASS\n")
        self.approve()
        self.assertIn("manual", z.load(self.root)["approved_by"])

    def test_process_reviewers_run_in_an_empty_sandbox_and_approve_as_process(self):
        st = self.start(agent_cmd=agent("goldfish_pass.py"))
        self.assertEqual(set(st["reviews"].values()), {"PASS"}, st["review_meta"])
        self.approve()
        self.assertIn("goldfish-process", z.load(self.root)["approved_by"])

    def test_reviewer_ignoring_the_nonce_protocol_blocks_approval(self):
        st = self.start(agent_cmd=agent("goldfish_rogue.py"))
        self.assertEqual(set(st["reviews"].values()), {"ERROR"})
        with self.assertRaises(SystemExit):
            self.approve()

    def test_revise_blocks_approval(self):
        st = self.start(agent_cmd=agent("goldfish_revise.py"))
        self.assertEqual(set(st["reviews"].values()), {"REVISE"})
        with self.assertRaises(SystemExit):
            self.approve()

    def test_spec_edit_after_review_blocks_verdict_and_approval(self):
        st = self.start(agent_cmd=agent("goldfish_pass.py"))
        spec = Path(self.root, z.D, "MIGRATION_SPEC.md")
        spec.write_text(spec.read_text(encoding="utf-8") + "\nextra\n", encoding="utf-8")
        with self.assertRaises(SystemExit):
            self.approve()
        with self.assertRaises(SystemExit):
            self.verdict("2-comprehension", "x")

    def test_full_profile_has_five_stages_and_lite_three(self):
        self.assertEqual(len(z.PROFILES["full"]), 5)
        self.assertEqual(len(z.PROFILES["lite"]), 3)
        self.assertEqual(len(self.start(profile="full")["review_nonces"]), 5)

    def test_resolve_worksheet_is_written(self):
        import argparse as ap
        self.start(agent_cmd=agent("goldfish_revise.py"))
        with quiet():
            z.cmd_resolve(ap.Namespace(root=str(self.root)))
        self.assertTrue(Path(self.root, z.D, "reviews", "RESOLVE.md").exists())


# ===================================================================== BUG 4
class TestJsonRobustness(unittest.TestCase):
    """BUG 4: stderr was concatenated to stdout before json.loads, so one warning crashed `design`."""

    def test_extract_json_ignores_junk_before_and_after(self):
        self.assertEqual(z.extract_json('warning: {oops\n{"a": 1}\ntrailing {x'), {"a": 1})
        self.assertEqual(z.extract_json('[warn] noise\n[1, 2, 3]\n'), [1, 2, 3])
        self.assertEqual(z.extract_json('{"a":1}\nwarning: script exited with code 1'), {"a": 1})

    def test_extract_json_respects_wanted_type_and_returns_none(self):
        self.assertEqual(z.extract_json('[1] {"k": 2}', dict), {"k": 2})
        self.assertIsNone(z.extract_json("no json here {"))

    def test_stdout_and_stderr_stay_separate(self):
        code, out, err = z.run([PY, "-c", "import sys; print('{\"ok\": 1}'); print('warning: x', file=sys.stderr)"])
        self.assertEqual((code, z.extract_json(out)), (0, {"ok": 1}))
        self.assertIn("warning", err)

    @unittest.skipUnless(tools_ok(), "needs Zig 0.17, zig-anything, node, git")
    def test_design_survives_a_failing_profile_workload(self):
        with tempfile.TemporaryDirectory() as t:
            root = make_project(t)
            Path(root, "src", "app.mjs").write_text('import "./missing-module.mjs";\n')
            git(root, "commit", "-qam", "break")
            r = zigrate_cli(root, "design", "--entry", "src/app.mjs")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn("Traceback", r.stderr)
            self.assertIn("WARNING", Path(root, z.D, "MIGRATION_SPEC.md").read_text(encoding="utf-8"))


# ===================================================================== BUG 5
class TestOwnershipDetection(unittest.TestCase):
    """BUG 5: any text mention of a tool name made EVERY function in the file 'owned'."""

    def owners(self, name):
        o = {}
        z._extract_owners("x.mjs", (FIX / "ownership" / name).read_text(encoding="utf-8"), o)
        return o

    def test_comment_mentions_are_not_ownership(self):
        self.assertEqual(self.owners("comment_mentions.mjs"), {})

    def test_rust_anything_block_owns_only_rebound_functions(self):
        self.assertEqual(self.owners("rust_anything_block.mjs"), {"x.mjs:slug": "rust-anything"})

    def test_zig_anything_marker_owns_the_renamed_function_only(self):
        self.assertEqual(self.owners("zig_integrated.mjs"), {"x.mjs:lev": "zig-anything"})

    def test_original_suffix_without_marker_is_not_ownership(self):
        self.assertEqual(self.owners("plain_original.mjs"), {})

    def test_fast_anything_env_token_in_code_marks_the_file(self):
        self.assertEqual(self.owners("fast_code_token.mjs"), {"x.mjs:*": "fast-anything"})

    def test_unclosed_rust_block_is_still_detected(self):
        o = {}
        z._extract_owners("y.mjs", "// >>> rust-anything: c is on.\nfoo = __rustAnything_c.foo\n", o)
        self.assertEqual(o, {"y.mjs:foo": "rust-anything"})

    def test_survey_blocks_only_the_rebound_function(self):
        with tempfile.TemporaryDirectory() as t:
            shutil.copytree(FIX / "ownership", Path(t, "src"))
            sv = z.survey(t)
            self.assertEqual(z.owner_of(sv, "src/rust_anything_block.mjs", "slug"), "rust-anything")
            self.assertIsNone(z.owner_of(sv, "src/rust_anything_block.mjs", "other"))
            self.assertIsNone(z.owner_of(sv, "src/comment_mentions.mjs", "other"))

    def test_fast_anything_marked_block_owns_the_marked_function_only(self):
        o = {}
        z._extract_owners("Foo.kt", "// >>> fast-anything: Foo.bar >>>\nfun bar() {}\n// <<< fast-anything: Foo.bar <<<\n", o)
        z._extract_owners("Expr.kt", "fun x() = /* // >>> fast-anything: Expr.x >>> */ call() /* // <<< fast-anything: Expr.x <<< */\n", o)
        self.assertEqual(o, {"Foo.kt:bar": "fast-anything", "Expr.kt:x": "fast-anything"})

    def test_fast_anything_state_json_marks_enabled_ports_only_and_clears_file_wildcard(self):
        with tempfile.TemporaryDirectory() as t:
            Path(t, "src").mkdir()
            Path(t, "src", "app.mjs").write_text("if (!process.env.FAST_ANYTHING_DISABLE) { lev(); }\nexport function other() {}\n")
            Path(t, ".fast").mkdir()
            Path(t, ".fast", "state.json").write_text(json.dumps({
                "ports": {
                    "app.lev": {"id": "app.lev", "file": "src/app.mjs", "func": "lev", "enabled": True},
                    "app.old": {"id": "app.old", "file": "src/app.mjs", "func": "old", "enabled": False},
                }
            }))
            sv = z.survey(t)
            self.assertEqual(z.owner_of(sv, "src/app.mjs", "lev"), "fast-anything")
            self.assertIsNone(z.owner_of(sv, "src/app.mjs", "old"))
            self.assertIsNone(z.owner_of(sv, "src/app.mjs", "other"))

    def test_rust_anything_map_json_query_marks_ports(self):
        with tempfile.TemporaryDirectory() as t:
            Path(t, "rust", "demo").mkdir(parents=True)
            Path(t, "src").mkdir()
            Path(t, "src", "app.mjs").write_text("export function slug() {}\n")
            orig_which, orig_run = z.shutil.which, z.run
            z.shutil.which = lambda cmd: cmd if cmd == "rust-anything" else None
            z.run = lambda cmd, cwd=".": (0, json.dumps({"ports": [{"unit": "src/app.mjs", "in_rust": ["slug"]}]}), "")
            try:
                o = {}
                z._query_tool_owners(t, o)
                self.assertEqual(o, {"src/app.mjs:slug": "rust-anything"})
            finally:
                z.shutil.which, z.run = orig_which, orig_run


# ===================================================================== BUG 6
class TestHotAttribution(unittest.TestCase):
    """BUG 6: a same-named function in another file borrowed the hot function's CPU percentage."""

    def test_same_name_in_another_file_gets_zero(self):
        by_file, no_file = z.parse_profile("/r", {"total_ns": 1000, "functions": [{"function": "parse", "file": "/r/src/a.mjs", "self_ns": 132}]})
        self.assertAlmostEqual(z.hot_for("/r", {"file": "src/a.mjs", "function": "parse"}, "app", by_file, no_file), 13.2)
        self.assertEqual(z.hot_for("/r", {"file": "src/b.mjs", "function": "parse"}, "app", by_file, no_file), 0.0)

    def test_unprofiled_run_gives_none(self):
        self.assertIsNone(z.hot_for("/r", {"file": "src/a.mjs", "function": "f"}, None, {}, {}))

    def test_profile_entries_without_a_file_fall_back_to_the_name(self):
        by_file, no_file = z.parse_profile("/r", {"total_ns": 100, "functions": [{"function": "g", "self_ns": 40}]})
        self.assertEqual(z.hot_for("/r", {"file": "src/x.mjs", "function": "g"}, "app", by_file, no_file), 40.0)

    @unittest.skipUnless(tools_ok(), "needs Zig 0.17, zig-anything, node, git")
    def test_real_profile_same_name_functions(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t, "p")
            (root / "src").mkdir(parents=True)
            (root / "src/a.mjs").write_text("export function parse(s) { let n = 0; for (let i = 0; i < s.length; i++) n = (n * 31 + s.charCodeAt(i)) | 0; return n; }\n")
            (root / "src/b.mjs").write_text("export function parse(s) { return s.length; }\n")
            (root / "src/app.mjs").write_text('import { parse as pa } from "./a.mjs"; import { parse as pb } from "./b.mjs";\n'
                                              'let t = 0; for (let i = 0; i < 60000; i++) { t += pa("hello world " + i + "x".repeat(i % 50)); t += pb("y"); } console.log(t);\n')
            git(root, "init", "-q")
            self.assertEqual(zigrate_cli(root, "design", "--entry", "src/app.mjs").returncode, 0)
            rows = {r["file"]: r for r in z.load(root)["decisions"] if r["function"] == "parse"}
            self.assertGreater(rows["src/a.mjs"]["hot_percent"], 1.0)
            self.assertEqual(rows["src/b.mjs"]["hot_percent"], 0.0)


# ===================================================================== BUG 7
class TestImportClassification(unittest.TestCase):
    """BUG 7: Node built-ins and aliases counted as third-party; Python < 3.10 flagged `import os`; only the first of `import a, b` was seen."""

    def test_node_builtins_are_not_third_party(self):
        third, alias = z.js_import_kinds('import { execSync } from "child_process";\nimport zlib from "zlib";\nimport fs from "fs/promises";\n'
                                         'import p from "node:path";\nconst os = require("os");\n')
        self.assertEqual((third, alias), ([], []))

    def test_alias_imports_are_reported_separately(self):
        third, alias = z.js_import_kinds('import { x } from "@/utils/x";\nimport y from "~/lib/y";\nimport z from "#internal/z";\n')
        self.assertEqual(third, [])
        self.assertEqual(len(alias), 3)

    def test_real_packages_are_third_party(self):
        third, _ = z.js_import_kinds('import _ from "lodash";\nimport k from "@scope/pkg/sub";\nconst m = await import("left-pad");\nconst n = require("chalk");\nimport "./local.js";\n')
        self.assertEqual(third, ["@scope/pkg", "chalk", "left-pad", "lodash"])

    def test_python_without_stdlib_module_names_uses_the_embedded_list(self):
        std = z.py_stdlib(None)  # what Python 3.9 gets: sys.stdlib_module_names does not exist
        self.assertTrue({"os", "json", "re", "pathlib"} <= std)
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(z.py_third_party(t, "m.py", "import os, json, re\n", stdlib=std), [])

    def test_python_comma_imports_see_every_module(self):
        std = z.py_stdlib(None)
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(z.py_third_party(t, "m.py", "import os, requests, numpy.linalg\nfrom yaml import safe_load\nfrom . import sibling\n", stdlib=std),
                             ["numpy", "requests", "yaml"])

    def test_local_python_modules_are_not_third_party(self):
        with tempfile.TemporaryDirectory() as t:
            Path(t, "helpers.py").write_text("x = 1\n")
            Path(t, "src", "pkg").mkdir(parents=True)
            self.assertEqual(z.py_third_party(t, "app.py", "import helpers\nimport pkg\n", stdlib=z.py_stdlib(None)), [])

    def test_unparsable_python_falls_back_to_regex(self):
        self.assertEqual(z.py_imports("import os, requests\ndef broken(:\n"), {"os", "requests"})

    def test_js_comments_do_not_create_third_party_imports(self):
        src = "// adapted from 'fast-levenshtein'\n/* import x from 'chalk'\n   require('lodash') */\nconst msg = \"loaded from 'fake-pkg'\";\nexport function ok(s) { return s.length; }\n"
        self.assertEqual(z.js_import_kinds(src), ([], []))


# ===================================================================== BUG 8 + 9
class TestSpecGeneration(unittest.TestCase):
    """BUG 8: a Levenshtein-specific mandate was injected into every JS spec. BUG 9: absolute local paths leaked into specs."""

    def test_spec_has_no_demo_function_leftovers(self):
        spec = z.render_spec(spec_ctx([row("hashStr")], notes={"hashStr": z.traits("for (i<s.length) h ^= s.charCodeAt(i); Math.imul(h,31)", False)}))
        for banned in ("DP row", "Levenshtein", "lev(", "min(m, n)"):
            self.assertNotIn(banned, spec)

    def test_string_semantics_note_only_for_functions_that_need_it(self):
        s = z.render_spec(spec_ctx([row("hashStr", order=1), row("add", order=2)],
                                   notes={"hashStr": z.traits("return s.charCodeAt(0)", False), "add": z.traits("return a + b", False)}))
        hash_part = s.split("`hashStr`")[1].split("`add`")[0]
        add_part = s.split("- `add`")[1].split("## 4.")[0]
        self.assertIn("utf8ToUtf16LeAlloc", hash_part)
        self.assertNotIn("utf8ToUtf16LeAlloc", add_part)

    def test_traits_cover_wrapping_floats_and_python(self):
        self.assertTrue(any("wrapping" in n for n in z.traits("h = Math.imul(h, 31) >>> 0", False)))
        self.assertTrue(any("Floats" in n for n in z.traits("return Math.sqrt(x)", False)))
        py = z.traits("def f(s):\n    return ord(s[0]) ** 2\n", True)
        self.assertTrue(any("code points" in n for n in py) and any("arbitrary precision" in n for n in py))
        self.assertEqual(z.traits("return a + b", False), [])

    def test_function_source_extracts_the_function_body(self):
        with tempfile.TemporaryDirectory() as t:
            Path(t, "a.mjs").write_text("export function a(s) {\n  return s.charCodeAt(0);\n}\nexport function b(x) { return x + 1; }\n")
            Path(t, "m.py").write_text("def f(s):\n    return ord(s)\n\ndef g(x):\n    return x\n")
            self.assertIn("charCodeAt", z.function_source(t, "a.mjs", 1))
            self.assertNotIn("x + 1", z.function_source(t, "a.mjs", 1))
            self.assertIn("ord(s)", z.function_source(t, "m.py", 1))
            self.assertNotIn("return x", z.function_source(t, "m.py", 1))

    def test_spec_never_contains_absolute_local_paths(self):
        ctx = spec_ctx([row("f")], entry="/home/alice/app/src/app.mjs", test="node /tmp/x/t.js",
                       warnings=["profiler said: /Users/bob/x failed at C:\\Users\\Dana\\app\\x.js", "see https://example.com/home/guide"])
        spec = z.render_spec(ctx)
        self.assertIsNone(re.search(r"/home/alice|/tmp/x|/Users/bob|C:\\Users", spec), spec)
        self.assertIn("<local-path>", spec)
        self.assertIn("https://example.com/home/guide", spec)

    def test_spec_gate_commands_are_machine_independent(self):
        spec = z.render_spec(spec_ctx([row("f")], wasm_budget={"max_bytes": 1000, "max_pages": 20}))
        self.assertIn("zigrate.py budget zig-port/<fn>/bridge/port.wasm --max-bytes 1000 --max-pages 20", spec)
        self.assertNotIn("wasm_budget.py", spec)

    def test_shipped_text_has_no_user_specific_paths(self):
        files = [SKILL / "SKILL.md", BUNDLE / "README.md", *SKILL.glob("references/*.md"), *SKILL.glob("scripts/*.py")]
        pat = re.compile(r"C:\\Users\\|/home/[a-z]|/Users/[a-z]")
        for f in files:
            self.assertIsNone(pat.search(f.read_text(encoding="utf-8")), f"user-specific path in {f.name}")


# ===================================================================== conflicts + improvements
class TestSkillStructure(unittest.TestCase):
    """CONFLICTS: one trigger, one ledger, no references outside the skill folder, no duplicate scripts."""

    def test_exactly_one_skill_entrypoint(self):
        self.assertEqual([p.parent.name for p in BUNDLE.glob("*/SKILL.md")], ["zigrate"])

    def test_frontmatter_is_valid(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        m = re.match(r"---\nname: ([a-z0-9-]+)\ndescription: (.+?)\n---\n", text, re.S)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), "zigrate")
        self.assertLess(len(m.group(2)), 1024)
        self.assertLess(len(text.splitlines()), 500)

    def test_every_relative_reference_exists_inside_the_skill(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        refs = set(re.findall(r"`((?:scripts|references)/[A-Za-z0-9_./-]+)`", text))
        self.assertTrue(refs)
        for r in refs:
            self.assertTrue((SKILL / r).exists(), f"dangling reference: {r}")
        self.assertNotIn("../", text)

    def test_single_ledger(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8") + "".join(p.read_text(encoding="utf-8") for p in SKILL.glob("references/*.md"))
        self.assertNotIn("PORT_MAP.md", text)
        self.assertNotIn("PORT_PLAN.md", text)

    def test_no_legacy_shell_duplicates_or_v1_scripts(self):
        self.assertEqual(list(SKILL.rglob("*.sh")), [])
        self.assertFalse((SCRIPTS / "zig_egm_v1.py").exists())
        self.assertFalse((SCRIPTS / "zig_egm.py").exists())

    def test_rust_anything_mechanism_is_described_correctly(self):
        ref = (SKILL / "references" / "rust-coexistence.md").read_text(encoding="utf-8")
        self.assertIn(">>> rust-anything:", ref)
        self.assertIn("RUST_ANYTHING_MODE", ref)
        self.assertIn("FAST_ANYTHING_DISABLE", ref)
        self.assertNotIn("rename the original, rebind the name", ref.lower())


class TestImprovements(unittest.TestCase):
    def test_php_and_csharp_route_to_rust_anything_not_unsupported(self):
        self.assertEqual(z.EXT[".cs"], "csharp")
        self.assertTrue({"php", "csharp", "go", "ruby", "java", "kotlin", "c"} <= z.RUST_ANYTHING_LANGS)
        with tempfile.TemporaryDirectory() as t:
            for name in ("a.php", "b.cs", "c.go", "d.cpp"):
                Path(t, name).write_text("x\n")
            sv = z.survey(t)
            self.assertTrue({"php", "csharp", "go"} <= set(sv["routable_to_rust_anything"]))
            self.assertEqual(sv["unsupported_languages"], ["cpp"])

    def test_skip_rules_apply_at_the_right_depth(self):
        with tempfile.TemporaryDirectory() as t:
            for p in ("src/build/x.mjs", "build/y.mjs", "rust/z.py", "src/rust/w.py", "node_modules/q/i.js", "src/node_modules/q/j.js"):
                Path(t, p).parent.mkdir(parents=True, exist_ok=True)
                Path(t, p).write_text("x\n")
            found = sorted(f.relative_to(t).as_posix() for f in z.src_files(t))
            self.assertEqual(found, ["src/build/x.mjs", "src/rust/w.py"])

    def test_git_dirty_detects_tracked_changes_only(self):
        if not shutil.which("git"):
            self.skipTest("git missing")
        with tempfile.TemporaryDirectory() as t:
            root = Path(t, "r")
            root.mkdir()
            (root / "a.txt").write_text("1")
            (root / "zig-port").mkdir()
            (root / "zig-port" / "u.txt").write_text("1")
            git(root, "init", "-q")
            git(root, "config", "user.email", "t@e.com")
            git(root, "config", "user.name", "t")
            git(root, "add", "-A")
            git(root, "commit", "-qm", "base")
            self.assertEqual(z.git_dirty(root), [])
            (root / "zig-port" / "u.txt").write_text("2")
            self.assertEqual(z.git_dirty(root), [])
            (root / "a.txt").write_text("2")
            self.assertEqual(len(z.git_dirty(root)), 1)
            (root / "untracked.txt").write_text("x")
            self.assertEqual(len(z.git_dirty(root)), 1)
        with tempfile.TemporaryDirectory() as t:
            self.assertIsNone(z.git_dirty(t))

    def test_drift_fails_closed_when_unit_state_is_unreadable(self):
        import argparse as ap
        with tempfile.TemporaryDirectory() as t:
            root = spec_project(t)
            z.save(root, {"decisions": [row("f")], "units": {}})
            original = z._za_status
            z._za_status = lambda r: None
            try:
                with self.assertRaises(SystemExit) as cm, quiet():
                    z.cmd_drift(ap.Namespace(root=str(root)))
                self.assertEqual(cm.exception.code, 2)
            finally:
                z._za_status = original

    def test_report_has_ownership_map_and_provenance(self):
        import argparse as ap
        with tempfile.TemporaryDirectory() as t:
            root = spec_project(t)
            sv = fake_survey(owners={"src/a.mjs:g": "rust-anything"})
            z.save(root, {"survey": sv, "decisions": [row("f"), row("g", target="skip", reason="owned")], "units": {"f": {"status": "integrated", "speedup_per_call": 4.4}},
                          "approved_by": "human", "review_profile": "lite", "reviews": {"2-comprehension": "PASS"}, "review_meta": {"2-comprehension": {"source": "manual", "reviewer": "r"}}})
            with quiet() as out:
                z.cmd_report(ap.Namespace(root=str(root)))
            text = out.getvalue()
            self.assertIn("| `f` | src/a.mjs | zig-anything |", text)
            self.assertIn("| `g` | src/a.mjs | rust-anything |", text)
            self.assertIn("source: manual", text)

    def test_python_39_compatibility(self):
        if shutil.which("vermin") is None:
            self.skipTest("vermin not installed (pip install vermin)")
        r = subprocess.run(["vermin", "--no-tips", "-t=3.9-", str(SCRIPTS / "zigrate.py"), str(SCRIPTS / "wasm_budget.py")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_quoted_agent_cmd_logs_full_reviewer_executable(self):
        import argparse as ap
        with tempfile.TemporaryDirectory() as t:
            root = spec_project(t)
            sp = Path(t, "space dir", "goldfish.py")
            sp.parent.mkdir()
            sp.write_text((FIX / "goldfish_pass.py").read_text(encoding="utf-8"), encoding="utf-8")
            with quiet():
                z.cmd_review(ap.Namespace(root=str(root), agent_cmd=f'"{PY}" "{sp}"', profile="lite"))
            meta = z.load(root)["review_meta"]["2-comprehension"]
            self.assertEqual(meta["reviewer"], PY)

    def test_two_units_in_same_file_update_source_hash_and_save_per_unit(self):
        import argparse as ap
        with tempfile.TemporaryDirectory() as t:
            root = spec_project(t, [row("f1"), row("f2", order=2)])
            src_f = Path(root, "src", "a.mjs")
            src_f.write_text("export function f1(x) { return x + 1; }\nexport function f2(x) { return x + 2; }\n")
            sp = Path(root, z.D, "MIGRATION_SPEC.md")
            st = z.load(root)
            st.update({
                "decisions": [row("f1"), row("f2", order=2)],
                "source_hashes": {"src/a.mjs": z.sha(src_f)},
                "approved_hash": z.sha(sp),
                "default_test": "node -e 0",
            })
            z.save(root, st)
            for fn in ("f1", "f2"):
                pz = Path(root, "zig-port", fn, "src", "port.zig")
                pz.parent.mkdir(parents=True)
                pz.write_text(f"pub fn {fn}(a: i32) i32 {{ return a; }}\n")

            orig_which, orig_zig, orig_run, orig_sh, orig_dirty, orig_za = (
                z.shutil.which, z.zig_info, z.run, z.sh, z.git_dirty, z._za_status
            )
            z.shutil.which = lambda cmd: cmd if cmd == "zig-anything" else None
            z.zig_info = lambda: ("zig", "0.17.1", True, "/std")
            z.git_dirty = lambda r: []
            z._za_status = lambda r: []
            z.run = lambda cmd, cwd=".": (0, json.dumps({"speedup": 2.5, "process_speedup": 2.0, "port_ns_per_call": 500.0}), "")

            def fake_sh(cmd, **kw):
                if cmd[:2] == ["zig-anything", "integrate"]:
                    if cmd[2] == "zig-port/f1":
                        src_f.write_text(src_f.read_text() + "// integrated f1\n")
                    elif cmd[2] == "zig-port/f2":
                        raise RuntimeError("boom on f2")
                return 0, "ok"

            z.sh = fake_sh
            try:
                with quiet(), self.assertRaises(RuntimeError):
                    z.cmd_execute(ap.Namespace(root=str(root), unit=None, agent_cmd=None, test=None, retries=1,
                                               min_speedup=1.3, allow_drift=False, allow_dirty=False, commit=False,
                                               max_wasm_bytes=None, max_wasm_gzip=None, max_wasm_pages=None, max_wasm_stack=None))
                saved = z.load(root)
                self.assertEqual(saved["units"]["f1"]["status"], "integrated")
                self.assertEqual(saved["source_hashes"]["src/a.mjs"], z.sha(src_f))
                self.assertNotEqual(saved["units"]["f2"]["status"], "skipped: source changed since design")
            finally:
                z.shutil.which, z.zig_info, z.run, z.sh, z.git_dirty, z._za_status = (
                    orig_which, orig_zig, orig_run, orig_sh, orig_dirty, orig_za
                )


# ===================================================================== end-to-end (real zig-anything)
@unittest.skipUnless(tools_ok(), "needs Zig 0.17, zig-anything, node, git")
class TestPipelineIntegration(unittest.TestCase):
    TEST_CMD = "node src/app.mjs && node src/app.mjs"  # compound on purpose: exercises the shell fix end to end

    def prepared(self, t):
        root = make_project(t)
        r = zigrate_cli(root, "design", "--entry", "src/app.mjs", "--test", self.TEST_CMD, "--max-wasm-bytes", "1000000", "--max-wasm-pages", "200")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = zigrate_cli(root, "review", "--profile", "lite", "--agent-cmd", agent("goldfish_pass.py"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = zigrate_cli(root, "approve")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return root

    def test_full_pipeline_integrates_commits_and_reports(self):
        with tempfile.TemporaryDirectory() as t:
            root = self.prepared(t)
            spec = Path(root, z.D, "MIGRATION_SPEC.md").read_text(encoding="utf-8")
            self.assertRegex(spec, r"`lev`.*\*\*zig\*\*")
            self.assertIsNone(re.search(r"/home/|/tmp/|C:\\", spec))
            r = zigrate_cli(root, "execute", "--agent-cmd", agent("fake_porter.py"), "--commit")
            self.assertIn("[lev] integrated", r.stdout, r.stdout + r.stderr)
            unit = z.load(root)["units"]["lev"]
            self.assertEqual(unit["status"], "integrated")
            self.assertGreater(unit["speedup_per_call"], 1.3)
            self.assertEqual(len(unit["attempts"]), 2, "bad first port must trigger one retry with diff feedback")
            self.assertIn("perf(zig): port lev", git(root, "log", "--oneline").stdout)
            self.assertEqual(z.git_dirty(root), [])
            self.assertIn("No drift detected.", zigrate_cli(root, "drift").stdout)
            self.assertIn("| `lev` | src/text.mjs | zig-anything |", zigrate_cli(root, "report").stdout)
            self.assertIn("already integrated", zigrate_cli(root, "execute").stdout)

    def test_failing_second_command_in_test_rolls_the_integration_back(self):
        with tempfile.TemporaryDirectory() as t:
            root = self.prepared(t)
            r = zigrate_cli(root, "execute", "--agent-cmd", agent("fake_porter.py"), "--test", 'node src/app.mjs && node -e "process.exit(3)"')
            self.assertEqual(z.load(root)["units"]["lev"]["status"], "integrate failed (auto-rolled back)", r.stdout + r.stderr)
            self.assertEqual(git(root, "diff", "--stat", "--", "src/text.mjs").stdout.strip(), "")

    def test_dirty_tree_is_refused_before_anything_is_touched(self):
        with tempfile.TemporaryDirectory() as t:
            root = self.prepared(t)
            Path(root, "src", "app.mjs").write_text(Path(root, "src", "app.mjs").read_text() + "\n// local edit\n")
            r = zigrate_cli(root, "execute", "--agent-cmd", agent("fake_porter.py"))
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("uncommitted", r.stdout + r.stderr)
            self.assertFalse(Path(root, "zig-port").exists())

    def test_wasm_build_script(self):
        r = subprocess.run([PY, str(HERE / "wasm" / "build_wasm.py")], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
        self.assertEqual(r.returncode, 0, r.stdout[-1500:] + r.stderr[-1500:])


if __name__ == "__main__":
    unittest.main(verbosity=2)
