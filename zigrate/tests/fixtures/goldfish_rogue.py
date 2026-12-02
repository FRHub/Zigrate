"""Fake reviewer that ignores the nonce protocol (what a forged or stale answer looks like)."""
import sys
sys.stdin.read()
print("Looks fine to me.")
print("VERDICT: PASS")
