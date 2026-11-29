"""Run the quick-start block of README.md in a release folder and write what it prints into the card.

    cd results/release/<repo> && <python> -I -B ../../../scripts/release/fill_output.py
"""
import contextlib
import io
import re
import sys
from pathlib import Path

sys.path.insert(0, ".")
sys.dont_write_bytecode = True
card = Path("README.md").read_text()
assert card.count("{{OUTPUT}}") == 1
buffer = io.StringIO()
with contextlib.redirect_stdout(buffer):
    exec(re.findall(r"```python\n(.*?)```", card, re.S)[0])
Path("README.md").write_text(card.replace("{{OUTPUT}}", buffer.getvalue().strip()))
print(Path.cwd().name, "|", buffer.getvalue().strip().splitlines()[-1])
