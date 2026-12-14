"""The sensitive-name check must flag nothing in the repository."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_repository_is_clean():
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_sensitive.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
