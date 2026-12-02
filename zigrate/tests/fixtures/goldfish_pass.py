"""Fake Goldfish reviewer that PASSES. Also proves isolation: it fails if its cwd is not an empty sandbox."""
import os, re, sys
prompt = sys.stdin.read()
if "NO memory" not in prompt:
    print("not a goldfish prompt"); sys.exit(2)
if os.listdir("."):
    print("LEAK: reviewer cwd is not an empty sandbox:", os.listdir(".")); sys.exit(3)
nonce = re.search(r"REVIEW-NONCE: (\w+)", prompt).group(1)
print("## Findings\nNo Blocker objections.\n")
print(f"NONCE: {nonce}")
print("VERDICT: PASS")
