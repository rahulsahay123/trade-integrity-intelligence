"""Build data/synthetic/documents/document_mentions.csv.

The mentions below were extracted from the synthetic PDFs by an AI model ahead of time
(so the live app spends no API credit on extraction). They are labelled
"AI interpretation" with review_status "Pending review" until an analyst accepts them.
This script locates each mention in its PDF and records the page number and the exact
sentence, so every proposed link can be checked against its source passage.

Run: python scripts/build_document_mentions.py
"""
import re
from pathlib import Path
import pandas as pd
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "data" / "synthetic" / "documents"

# doc_id, text to find, entity kind, linked code (blank if not in any structured table), relation
MENTIONS = [
    ("DOC-SR-00213", "Nordline Logistics Ltd", "Organization", "Organization_023", "carrier on the bill of lading"),
    ("DOC-SR-00213", "Brightharbor Freight", "Organization", "Organization_013", "sea consignee"),
    ("DOC-SR-00213", "Tallow Bay Traders", "Organization", "", "road consignee on the CMR; same address as Brightharbor Freight"),
    ("DOC-SR-00213", "Kaspar Venn", "Person", "PER-001", "driver of the onward road leg; says he works for the carrier"),
    ("DOC-SR-00213", "Eastline (Group_001)", "CFGroup", "Group_001", "provisional Counterfeit Group of the seized goods"),
    ("DOC-SR-00182", "Nordline Logistics Ltd", "Organization", "Organization_023", "carrier of a transit shipment through Port Ansel"),
    ("DOC-FR-G001", "Group_001", "CFGroup", "Group_001", "forensic profile; production type machine made (extract says Unknown)"),
    ("DOC-FR-G001", "Free Zone Q (Country_003)", "Country", "Country_003", "suspected country of origin of the group"),
    ("DOC-TD-0016", "Tallow Bay Traders", "Organization", "", "road consignee; shares the sea consignee's address"),
    ("DOC-TD-0016", "Kaspar Venn", "Person", "PER-001", "carrier's driver on the CMR"),
    ("DOC-CN-CASE01", "Nordline Logistics Limited", "Organization", "CIP-E-001", "reportedly ships for Tallow Bay Traders (unconfirmed informant)"),
    ("DOC-CN-CASE01", "Selmar Distribution", "Organization", "CIP-E-005", "reportedly supplied by Tallow Bay Traders; no supporting record"),
    ("DOC-TP-00187", "Group_005", "CFGroup", "Group_005", "provisional group of test-purchase samples"),
    ("DOC-MS-051-2032-W2", "Eastline (Group_001)", "CFGroup", "Group_001", "dominant group among counterfeit packs in the survey wave"),
]


def sentences(text):
    flat = re.sub(r"\s+", " ", text)
    return re.split(r"(?<=[.!?])\s+", flat)


def main():
    reg = pd.read_csv(DOCS / "document_register.csv", dtype=str).set_index("doc_id")
    rows = []
    for doc_id, needle, kind, code, relation in MENTIONS:
        pdf = PdfReader(str(DOCS / reg.file_name[doc_id]))
        page, passage = None, None
        for i, pg in enumerate(pdf.pages, start=1):
            txt = pg.extract_text() or ""
            if needle in re.sub(r"\s+", " ", txt):
                page = i
                passage = next((s for s in sentences(txt) if needle in s), needle)[:400]
                break
        if page is None:
            raise SystemExit(f"'{needle}' not found in {doc_id}")
        rows.append(dict(doc_id=doc_id, page=page, mention=needle, entity_kind=kind, linked_code=code,
                         relation=relation, passage=passage, label="AI interpretation",
                         review_status="Pending review", record_origin="synthetic"))
    out = pd.DataFrame(rows)
    out.to_csv(DOCS / "document_mentions.csv", index=False)
    print(out[["doc_id", "page", "mention", "linked_code"]].to_string(index=False))


if __name__ == "__main__":
    main()
