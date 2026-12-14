"""Generate the synthetic gap-fill data: python scripts/run_synthesize.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tii.synthesize import run  # noqa: E402

tables, anchors = run()
for k, v in tables.items():
    print(f"{k}: {len(v)} rows")
print("anchors:", anchors)
