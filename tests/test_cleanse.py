"""Cleansing must not lose records and must keep lineage."""
import sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from tii.cleanse import run  # noqa: E402

TABLES, DQ = run()


def test_no_records_lost():
    raw_events = pd.read_excel(ROOT / "data/client_extract/raw/EFR_Events.xlsx")
    assert (TABLES["efr_event"].source_file == "EFR_Events.xlsx").sum() == raw_events["Event reference number"].nunique()
    assert len(TABLES["efr_sample"]) == len(pd.read_excel(ROOT / "data/client_extract/raw/EFR_Product_Samples.xlsx"))
    assert len(TABLES["efr_party"]) == len(pd.read_excel(ROOT / "data/client_extract/raw/EFR_Transport.xlsx"))


def test_lineage_columns_everywhere():
    for name, df in TABLES.items():
        assert {"source_file", "source_row", "record_origin"} <= set(df.columns), name
        assert df.source_file.notna().all(), name


def test_every_issue_has_rule_and_action():
    assert DQ.rule_id.notna().all() and DQ.action.isin(["Fixed automatically", "Flagged for review"]).all()


def test_keys_unique():
    assert TABLES["efr_event"].event_key.is_unique
    assert TABLES["efr_sample"].sample_key.is_unique
