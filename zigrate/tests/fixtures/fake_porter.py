"""Stateless fake porter agent. First answer (empty DIFF FEEDBACK) is the known-bad port, later answers the good port."""
import pathlib, re, sys
prompt = sys.stdin.read()
fn = re.search(r"Port the function `(\w+)`", prompt).group(1)
here = pathlib.Path(__file__).parent / "ports"
feedback = prompt.split("===== DIFF FEEDBACK =====")[-1].strip()
bad, good = here / f"{fn}.bad.zig", here / f"{fn}.zig"
src = bad.read_text() if (bad.exists() and not feedback) else good.read_text()
print("```zig\n" + src + "\n```")
