"""Each planted scenario must be visible in the generated data, and generated data must be labelled."""
import sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from tii.synthesize import run  # noqa: E402

T, A = run()


def share(df):
    return (df.genuine_vs_counterfeit == "Counterfeit").mean()


def test_q1_rising_counterfeit_brand_008_in_country_051():
    p = T["mps_pack"]
    s = p[(p.market == "Country_051") & (p.brand == "Brand_008")]
    assert share(s[s.wave_id.str.contains("2028")]) < 0.08 and share(s[s.wave_id.str.contains("2032")]) > 0.25


def test_q2_insufficient_evidence_country_054_2028():
    p, e = T["mps_pack"], T["syn_event"]
    assert (p[(p.market == "Country_054") & p.wave_id.str.contains("2028")].groupby("wave_id").size() < 50).all()
    assert not ((e.country == "Country_054") & e.event_date.astype(str).str.startswith("2028")).any()


def test_q3_recurring_carrier_and_cip_match():
    pt = T["syn_party"]
    assert (pt[(pt.organization == "Organization_023") & (pt.organization_role == "Carrier")].shipment_id.nunique() >= 15)
    assert "Nordline Logistics Limited" in set(T["cip_entity"].entity_name)


def test_q4_new_route_from_mid_2031():
    legs, sh = T["syn_routing_leg"], T["syn_shipment"]
    new = legs[(legs.location == "Location_004")].shipment_id
    assert pd.to_datetime(sh[sh.shipment_id.isin(new)].event_date).min() >= pd.Timestamp("2031-07-01")


def test_q5_relationship_without_evidence():
    r = T["cip_relationship"]
    assert r[r.relationship_id == "CIP-R-003"].evidence_ref.isna().all()


def test_everything_generated_is_labelled():
    for name, df in T.items():
        assert df.record_origin.isin(["synthetic", "simulated (CIP)"]).all(), name
