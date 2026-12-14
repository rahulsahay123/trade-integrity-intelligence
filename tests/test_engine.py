"""Analytics engine: semantic layer, knowledge graph, roles and source tracing."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tii import semantic, graph  # noqa: E402
from tii.security import ROLES  # noqa: E402
from tii.tools import Session, execute  # noqa: E402
from tii.tracing import Ledger, audit_entry  # noqa: E402


def test_planted_verdicts():
    v = lambda **k: semantic.compare_sources(**k)[1]["verdict"]  # noqa: E731
    assert v(market="Country_051", brand="Brand_008").startswith("Corresponds")
    assert "transit" in v(market="Country_009", brand="Brand_010")
    assert "blind spot" in v(market="Country_018")
    assert v(market="Country_054", year_from=2028, year_to=2028) == "Insufficient evidence"


def test_drill_down_reaches_file_and_row():
    _, ev = semantic.query_metrics(["events"], filters={"market": "Country_051"})
    recs = semantic.source_records(ev["lineage"])
    assert {"EFR_Events.xlsx", "syn_event.csv"} <= set(recs.source_file)
    assert recs.source_row.notna().all()


def test_graph_path_cites_document_pages():
    p = graph.find_path(graph.graph(), "Kaspar Venn", "Selmar Distribution")
    assert p["found"] and any(h.get("page") for h in p["hops"])
    assert p["hops"][-1]["relationship"] == "CASE_RELATIONSHIP"


def test_recurring_carrier_has_match_and_documents():
    df = graph.recurring_entities(graph.graph(), "Organization", 10)
    top = df.iloc[0]
    assert top.entity_id == "Organization_023" and "CIP-E-001" in top.case_platform_matches and "DOC-SR-00213" in top.documents


def test_missing_evidence_found():
    assert any("CIP-R-003" in x for x in graph.review_items(graph.graph())["missing_evidence"])


def test_market_role_sees_only_its_market_and_no_case_data():
    s = Session(ROLES["market"])
    assert "error" in execute("compare_sources", {"market": "Country_009"}, s)
    assert not graph.entity_profile(graph.for_role(ROLES["market"]), "Tallow Bay Traders")["found"]
    out = execute("query_metrics", {"metrics": ["events"], "dimensions": ["market"]}, s)
    assert {r["market"] for r in out["data"]} == {"Country_051"}


def test_number_check_catches_wrong_numbers():
    s = Session(ROLES["global"])
    execute("find_changes", {"metric": "survey_counterfeit_share", "by": "market", "filters": {"brand": "Brand_008"}}, s)
    good, bad, none = s.ledger.verify([
        {"text": "Share rose from 4.6% to 34.6%, up 30 percentage points.", "label": "Calculated result", "evidence_ids": ["E1"]},
        {"text": "Share rose to 41%.", "label": "Calculated result", "evidence_ids": ["E1"]},
        {"text": "Enforcement rose too.", "label": "Source fact", "evidence_ids": []}])
    assert good["check"] == "Verified" and bad["check"].startswith("Number not found") and none["check"] == "No evidence cited"


def test_audit_entry_has_versions_and_evidence():
    s = Session(ROLES["global"])
    execute("query_metrics", {"metrics": ["events"]}, s)
    e = audit_entry("q", "Global analyst", "claude-haiku-5-5", s.ledger, {"answer_markdown": "a"}, [], "v1", "v2")
    assert e["evidence"].startswith("[") and e["semantic_model_version"] == "v1"
