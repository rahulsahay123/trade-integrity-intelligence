"""Search the synthetic PDFs page by page. Returns the document, page number and passage,
so a cited passage can always be opened at its source."""
from __future__ import annotations
import math
import re
from functools import lru_cache
from pypdf import PdfReader
from .config import DOCS_DIR
from .model import query
from .security import Role


@lru_cache(maxsize=1)
def passages() -> list[dict]:
    reg = query("SELECT doc_id, doc_type, file_name, record_origin FROM document_register")
    out = []
    for r in reg.itertuples():
        for page_no, page in enumerate(PdfReader(str(DOCS_DIR / r.file_name)).pages, start=1):
            text = re.sub(r"[ \t]+", " ", page.extract_text() or "")
            for para in re.split(r"(?<=[.!?])\s+(?=[A-Z])|\n(?=\d+\. )", text):
                para = " ".join(para.split())
                if len(para) > 40 and "SYNTHETIC DOCUMENT" not in para:
                    out.append({"doc_id": r.doc_id, "doc_type": r.doc_type, "file_name": r.file_name, "page": page_no,
                                "passage": para[:500], "origin": r.record_origin})
    return out


def _tok(s):
    return re.findall(r"[a-z0-9_]+", s.lower())


def search(q: str, role: Role | None = None, k: int = 4) -> list[dict]:
    ps = [p for p in passages() if not (role and not role.case_platform and p["origin"].startswith("simulated"))]
    qt = set(_tok(q))
    n = len(ps) or 1
    df = {t: sum(1 for p in ps if t in _tok(p["passage"])) for t in qt}
    hits = []
    for p in ps:
        toks = _tok(p["passage"])
        score = sum(toks.count(t) * math.log(1 + n / (1 + df[t])) for t in qt)
        if score > 0:
            hits.append({**p, "score": round(score, 2)})
    return sorted(hits, key=lambda x: -x["score"])[:k]
