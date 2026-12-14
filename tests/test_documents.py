"""Every document must be listed in the register, be 2-3 pages, carry the synthetic footer,
and point only at records that exist in the data."""
from pathlib import Path
import pandas as pd
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "data" / "synthetic" / "documents"
S = ROOT / "data" / "synthetic" / "structured"
REG = pd.read_csv(DOCS / "document_register.csv", dtype=str).fillna("")


def test_register_matches_files():
    assert set(REG.file_name) == {p.name for p in DOCS.glob("*.pdf")}


def test_page_count_footer_and_metadata():
    for r in REG.itertuples():
        pdf = PdfReader(str(DOCS / r.file_name))
        assert 2 <= len(pdf.pages) <= 3, r.file_name
        for page in pdf.pages:
            assert "SYNTHETIC DOCUMENT" in page.extract_text(), r.file_name
        kw = pdf.metadata.get("/Keywords", "")
        assert f"doc_id={r.doc_id}" in kw and f"record_origin={r.record_origin}" in kw, r.file_name


def test_links_point_at_existing_records():
    events = set(pd.read_csv(S / "syn_event.csv").event_key)
    samples = set(pd.read_csv(S / "syn_sample.csv").sample_key)
    ships = set(pd.read_csv(S / "syn_shipment.csv").shipment_id)
    cases = set(pd.read_csv(S / "cip_case.csv").case_id)
    waves = set(pd.read_csv(S / "mps_pack.csv").wave_id)
    for r in REG.itertuples():
        assert not r.event_key or r.event_key in events, r.doc_id
        assert not r.shipment_id or r.shipment_id in ships, r.doc_id
        assert all(k in samples for k in filter(None, r.sample_keys.split(","))), r.doc_id
        assert not r.case_id or r.case_id in cases, r.doc_id
        assert not r.survey_wave or r.survey_wave in waves, r.doc_id


def test_case_platform_evidence_points_at_a_document():
    rel = pd.read_csv(S / "cip_relationship.csv").dropna(subset=["evidence_ref"])
    doc_refs = [e.split(":", 1)[1] for e in rel.evidence_ref if e.startswith("DOC:")]
    assert doc_refs and all(d in set(REG.doc_id) for d in doc_refs)
