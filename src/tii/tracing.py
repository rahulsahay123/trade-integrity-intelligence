"""Source tracing: evidence registry, number verification and audit log.

1. Every tool result is registered as evidence with an ID (E1, E2, ...).
2. Every statement in an answer must cite evidence IDs; source facts and calculated results
   without evidence are marked "No evidence cited".
3. Every number in a statement is checked against the numbers in the evidence it cites.
   Mismatches are marked "Number not found in evidence".
4. Each evidence item can be expanded to its source records (file and row) or document page.
5. Each question and answer is written to an audit log (Neo4j when connected, and CSV download).
"""
from __future__ import annotations
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
import pandas as pd

NUM = re.compile(r"(?<![\w.])[-+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?%?|(?<![\w.])[-+]?\d+(?:\.\d+)?%?")
YEARLIKE = re.compile(r"^(19|20)\d{2}$")


def numbers_in_text(text: str) -> list[tuple[str, float, bool]]:
    """Numbers a reader would check: excludes years, codes such as Country_051 or EV-00213, and list markers."""
    out = []
    for m in NUM.finditer(text or ""):
        raw = m.group(0)
        start = m.start()
        before = text[max(0, start - 1):start]
        if before in ("_", "-") or YEARLIKE.match(raw.lstrip("+-")):
            continue
        after = text[m.end():m.end() + 20].lower()
        is_pct = raw.endswith("%") or after.lstrip().startswith(("percentage point", "pp", "per cent", "percent",
                                                                  "point", "pts", "pt "))
        val = float(raw.rstrip("%").replace(",", ""))
        if not is_pct and abs(val) < 10 and val == int(val):   # small counts like "2 hops" are not checked
            continue
        out.append((raw, val, is_pct))
    return out


def numbers_in_data(obj) -> set[float]:
    vals = set()
    if isinstance(obj, pd.DataFrame):
        for c in obj.select_dtypes("number").columns:
            vals |= {float(v) for v in obj[c].dropna().tolist()}
        for c in obj.select_dtypes(exclude="number").columns:
            for v in obj[c].dropna().astype(str):
                vals |= {x[1] for x in numbers_in_text(v)}
    elif isinstance(obj, dict):
        for v in obj.values():
            vals |= numbers_in_data(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            vals |= numbers_in_data(v)
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        vals.add(float(obj))
    elif isinstance(obj, str):
        vals |= {x[1] for x in numbers_in_text(obj)} | {x[1] / 100 for x in numbers_in_text(obj) if x[2]}
    return vals


def matches(value: float, is_pct: bool, pool: set[float]) -> bool:
    cands = [value / 100, value] if is_pct else [value]
    for c in cands:
        for p in pool:
            tol = 0.0051 if (is_pct and abs(p) <= 1.5) else max(0.5, abs(p) * 0.006)
            if abs(c - p) <= tol or abs(abs(c) - abs(p)) <= tol:     # allow "up 30 pp" vs +0.30
                return True
    return False


@dataclass
class Evidence:
    eid: str
    tool: str
    step: str
    data: object = None
    detail: dict = field(default_factory=dict)

    @property
    def numbers(self) -> set[float]:
        return numbers_in_data(self.data) | numbers_in_data({k: v for k, v in self.detail.items()
                                                              if k not in ("sql", "params", "lineage")})


@dataclass
class Ledger:
    items: dict = field(default_factory=dict)

    def add(self, tool: str, step: str, data=None, **detail) -> str:
        eid = f"E{len(self.items) + 1}"
        self.items[eid] = Evidence(eid, tool, step, data, detail)
        return eid

    def verify(self, statements: list[dict]) -> list[dict]:
        out = []
        for s in statements:
            ids = [i for i in s.get("evidence_ids", []) if i in self.items]
            needs = s.get("label") in ("Source fact", "Calculated result")
            pool = set().union(*[self.items[i].numbers for i in ids]) if ids else set()
            nums = numbers_in_text(s.get("text", ""))
            bad = [raw for raw, v, p in nums if not matches(v, p, pool)]
            if needs and not ids:
                status = "No evidence cited"
            elif bad:
                status = f"Number not found in evidence: {', '.join(bad)}"
            else:
                status = "Verified" if (ids and nums) else ("Evidence cited" if ids else "Interpretation")
            out.append({**s, "evidence_ids": ids, "check": status})
        return out

    def verify_answer(self, text: str) -> list[str]:
        pool = set().union(*[e.numbers for e in self.items.values()]) if self.items else set()
        return [raw for raw, v, p in numbers_in_text(text) if not matches(v, p, pool)]


def audit_entry(question: str, role: str, model: str, ledger: Ledger, final: dict, verified: list[dict],
                semantic_version: str, data_version: str) -> dict:
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "role": role, "model": model, "question": question,
        "answer": final.get("answer_markdown", "")[:4000],
        "statements": json.dumps([{k: s.get(k) for k in ("text", "label", "evidence_ids", "check")} for s in verified]),
        "evidence": json.dumps([{"id": e.eid, "tool": e.tool, "step": e.step,
                                 "sql": e.detail.get("sql"), "row_origin": e.detail.get("row_origin")}
                                for e in ledger.items.values()], default=str),
        "unverified_numbers": ", ".join(s["check"] for s in verified if s["check"].startswith("Number")),
        "semantic_model_version": semantic_version, "data_version": data_version,
    }
