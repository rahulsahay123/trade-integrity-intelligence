"""Run the data-cleansing step: python scripts/run_cleanse.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tii.cleanse import run  # noqa: E402

tables, dq = run()
for k, v in tables.items():
    print(f"{k}: {len(v)} rows")
print(f"dq_issues: {len(dq)} entries -> docs/DATA_QUALITY.md")
