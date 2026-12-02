"""Fake Goldfish reviewer that asks for a revision."""
import re, sys
prompt = sys.stdin.read()
nonce = re.search(r"REVIEW-NONCE: (\w+)", prompt).group(1)
print("Blocker: the gate is not enforced.\n")
print(f"NONCE: {nonce}")
print("VERDICT: REVISE")
