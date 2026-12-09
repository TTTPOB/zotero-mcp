"""Check the source tree using a temporary uv environment, without installing it.

Pass ``--fast`` to swap the full pytest run for the tagged registry tests.
"""

import subprocess
import sys
from pathlib import Path

fast = "--fast" in sys.argv[1:]
test_args = ["pytest", "-q", "-m", "registry"] if fast else ["pytest", "-q"]

root = Path(__file__).resolve().parents[1]
for args in (
    ("ruff", "check", "."),
    ("ruff", "format", "--check", "."),
    ("pyrefly", "check"),
    tuple(test_args),
):
    result = subprocess.run([sys.executable, "-m", *args], cwd=root, check=False)
    if result.returncode:
        raise SystemExit(result.returncode)
