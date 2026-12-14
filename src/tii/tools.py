"""Tools the assistant can call. Each applies the user's role first, registers its result as
evidence (E1, E2, ...) and returns a compact preview that includes the evidence ID.
Chart tools (make_chart, show_network) only record a chart request; the app draws it from the evidence."""
from __future__ import annotations
import json
from dataclasses import dataclass, field
import pandas as pd
from . import semantic, graph, documents
from .model import query, names
from .security import Role
from .tracing import Ledger


@dataclass
class Session:
    role: Role
    use_names: bool = True
    persona: str = "Research analyst"
    ledger: Ledger = field(default_factory=Ledger)
    final: dict | None = None
    figures: list = field(default_factory=list)

    def new_turn(self):
        self.ledger, self.final, self.figures = Ledger(), None, []


def preview(df: pd.DataFrame, n: int = 30) -> list:
    d = df.head(n).copy()
    for c in d.columns:
        if pd.api.types.is_float_dtype(d[c]):
            d[c] = d[c].round(4)
    return json.loads(d.to_json(orient="records", date_format="iso"))


S_ARR = {"type": "array", "items": {"type": "string"}}
TOOLS = [
    {"name": "get_catalog", "description": "List governed metrics, dimensions, markets, brands and CF Groups this role can use. Call first if unsure which metric or code to use.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "query_metrics", "description": "Run governed metrics, grouped by dimensions, with optional filters. Metrics in one call must share a source: survey_* (Market Pack Survey), events/seizure_events/quantity_seized (event), samples/counterfeit_samples/events_with_counterfeit (sample).",
     "input_schema": {"type": "object", "properties": {"metrics": S_ARR, "dimensions": S_ARR,
         "filters": {"type": "object", "description": "dimension -> value or list, e.g. {\"market\": \"Country_051\"}"},
         "year_from": {"type": "integer"}, "year_to": {"type": "integer"}}, "required": ["metrics"]}},
    {"name": "find_changes", "description": "Business question 1: rank where an indicator changed most between the first and last half-year, by one dimension.",
     "input_schema": {"type": "object", "properties": {"metric": {"type": "string"}, "by": {"type": "string"},
         "filters": {"type": "object"}, "year_from": {"type": "integer"}, "year_to": {"type": "integer"}}, "required": ["metric", "by"]}},
    {"name": "compare_sources", "description": "Business question 2: compare survey indicators with enforcement records for one market (optionally a brand or CF Group) by half-year; returns corresponds / diverges / insufficient evidence with reasons.",
     "input_schema": {"type": "object", "properties": {"market": {"type": "string"}, "brand": {"type": "string"},
         "cf_group": {"type": "string"}, "year_from": {"type": "integer"}, "year_to": {"type": "integer"}}, "required": ["market"]}},
    {"name": "route_patterns", "description": "Business question 4: shipment routes (ordered routing points), number of shipments, first and last seen, carriers; flags routes first seen in the last 18 months.",
     "input_schema": {"type": "object", "properties": {"destination_market": {"type": "string"}, "via_location": {"type": "string"},
         "since_year": {"type": "integer"}}}},
    {"name": "cf_group_footprint", "description": "Where a Counterfeit Group appears: enforcement events and samples by market and year, survey packs with that group, suspected origin and brands.",
     "input_schema": {"type": "object", "properties": {"cf_group": {"type": "string"}}, "required": ["cf_group"]}},
    {"name": "recurring_entities", "description": "Business question 3: organisations, persons or locations that recur across events, with roles, countries, dates, proposed case-platform matches and documents mentioning them.",
     "input_schema": {"type": "object", "properties": {"kind": {"type": "string", "enum": ["Organization", "Person", "Location", "CFGroup"]},
         "min_events": {"type": "integer"}, "market": {"type": "string"}}, "required": ["kind"]}},
    {"name": "entity_profile", "description": "Everything the knowledge graph holds about one entity: attributes, connections by type, recent events with source file and row.",
     "input_schema": {"type": "object", "properties": {"ref": {"type": "string", "description": "code, name or display name"}}, "required": ["ref"]}},
    {"name": "find_connection", "description": "Shortest meaningful path between two entities; each hop shows relationship, origin, confidence, review status and, for documents, page and passage.",
     "input_schema": {"type": "object", "properties": {"a": {"type": "string"}, "b": {"type": "string"}}, "required": ["a", "b"]}},
    {"name": "search_documents", "description": "Search the PDFs; returns document, page and passage to quote as evidence.",
     "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}},
    {"name": "case_brief", "description": "Business question 5: for an entity, CF Group, case or market: what is available, which connections need expert review, what evidence is missing.",
     "input_schema": {"type": "object", "properties": {"focus": {"type": "string"}}, "required": ["focus"]}},
    {"name": "source_records", "description": "List the individual records behind a previous evidence item, with source file and row.",
     "input_schema": {"type": "object", "properties": {"evidence_id": {"type": "string"}}, "required": ["evidence_id"]}},
    {"name": "make_chart", "description": "Draw a chart from the table in an earlier evidence item. Use when a trend or comparison is easier to see than read. Use column names exactly as returned.",
     "input_schema": {"type": "object", "properties": {"evidence_id": {"type": "string"},
         "kind": {"type": "string", "enum": ["line", "bar"]}, "x": {"type": "string"}, "y": {"type": "string"},
         "series": {"type": "string", "description": "optional column that splits lines or bars"},
         "highlight": {**S_ARR, "description": "series values the story is about; others are drawn in grey (line only)"},
         "percent": {"type": "boolean"}, "title": {"type": "string"}}, "required": ["evidence_id", "kind", "x", "y", "title"]}},
    {"name": "show_network", "description": "Show the network around one entity (organisation, person, location, CF Group, case entity or document).",
     "input_schema": {"type": "object", "properties": {"focus": {"type": "string"}, "hops": {"type": "integer", "minimum": 1, "maximum": 3},
         "title": {"type": "string"}}, "required": ["focus", "title"]}},
    {"name": "respond", "description": "ALWAYS call last. Every statement must cite the evidence IDs (E1, E2...) it relies on.",
     "input_schema": {"type": "object", "properties": {
         "answer_markdown": {"type": "string", "description": "Short answer, lead with the finding."},
         "statements": {"type": "array", "items": {"type": "object", "properties": {
             "text": {"type": "string"},
             "label": {"type": "string", "enum": ["Source fact", "Calculated result", "AI interpretation", "Assumption"]},
             "evidence_ids": S_ARR}, "required": ["text", "label", "evidence_ids"]}},
         "limitations": {"type": "string"}, "followups": {**S_ARR, "description": "Three short follow-up questions."},
         "clarifying_question": {"type": "string"}}, "required": ["answer_markdown", "statements", "followups"]}},
]


def execute(name: str, a: dict, s: Session) -> dict:
    r, L = s.role, s.ledger
    if name == "get_catalog":
        cat = semantic.catalog()
        mk = query("SELECT DISTINCT market FROM survey_pack").market.tolist()
        cat.update(survey_markets=[m for m in mk if not r.markets or m in r.markets],
                   display_names=names() if s.use_names else "off; use codes",
                   top_cf_groups=query("SELECT cf_group, count(*) n FROM sample WHERE cf_group IS NOT NULL GROUP BY 1 ORDER BY 2 DESC LIMIT 10").cf_group.tolist(),
                   role={"name": r.name, "markets": list(r.markets) or "all", "case_platform": r.case_platform})
        return cat
    if name == "query_metrics":
        df, ev = semantic.query_metrics(a["metrics"], a.get("dimensions"), a.get("filters"), a.get("year_from"), a.get("year_to"), role=r)
        eid = L.add(name, f"Governed metrics: {', '.join(a['metrics'])}", df, **ev)
        return {"evidence_id": eid, "rows": len(df), "data": preview(df), "row_origin": ev["row_origin"],
                "definitions": {k: f"{v['definition']} [{v['status']}]" for k, v in ev["metrics"].items()}}
    if name == "find_changes":
        df, ev = semantic.find_changes(a["metric"], a["by"], a.get("filters"), a.get("year_from"), a.get("year_to"), role=r)
        eid = L.add(name, f"Change analysis: {a['metric']} by {a['by']}", df, **ev)
        return {"evidence_id": eid, "periods_compared": ev.get("periods_compared"), "data": preview(df), "row_origin": ev["row_origin"]}
    if name == "compare_sources":
        if r.markets and a["market"] not in r.markets:
            return {"error": f"{a['market']} is not available to the role {r.name}."}
        df, ev = semantic.compare_sources(a["market"], a.get("brand"), a.get("cf_group"), a.get("year_from"), a.get("year_to"), role=r)
        eid = L.add(name, f"Survey vs enforcement: {a['market']} {a.get('brand') or ''}".strip(), df, **ev,
                    lineage=ev["enforcement_evidence"]["lineage"])
        return {"evidence_id": eid, "verdict": ev["verdict"], "reasons": ev["reasons"], "data": preview(df),
                "row_origin": ev["row_origin"], "rules": "placeholder thresholds in config/semantic_model.yaml"}
    if name == "route_patterns":
        return _routes(a, s)
    if name == "cf_group_footprint":
        return _footprint(a["cf_group"], s)
    G = graph.for_role(r)
    if name == "recurring_entities":
        df = graph.recurring_entities(G, a["kind"], a.get("min_events", 2), a.get("market"))
        eid = L.add(name, f"Knowledge graph: recurring {a['kind']}", df, graph_store=graph.backend_name())
        return {"evidence_id": eid, "data": preview(df, 12), "note": "Case-platform matches are proposals pending expert review."}
    if name == "entity_profile":
        p = graph.entity_profile(G, a["ref"])
        eid = L.add(name, f"Knowledge graph: profile of {a['ref']}", p, graph_store=graph.backend_name())
        return {"evidence_id": eid, **p}
    if name == "find_connection":
        p = graph.find_path(G, a["a"], a["b"])
        eid = L.add(name, f"Knowledge graph: {a['a']} to {a['b']}", p, graph_store=graph.backend_name())
        return {"evidence_id": eid, **p}
    if name == "search_documents":
        hits = documents.search(a["query"], role=r)
        eid = L.add(name, f"Document search: {a['query']}", hits, passages=hits)
        return {"evidence_id": eid, "passages": hits}
    if name == "case_brief":
        return _case_brief(a["focus"], G, s)
    if name == "source_records":
        ev = L.items.get(a["evidence_id"])
        if not ev or "lineage" not in ev.detail:
            return {"error": "That evidence item has no record-level lineage (graph or document evidence cites its own sources)."}
        df = semantic.source_records(ev.detail["lineage"])
        eid = L.add(name, f"Source records for {a['evidence_id']}", df)
        return {"evidence_id": eid, "records": len(df), "data": preview(df, 25)}
    if name == "make_chart":
        return _make_chart(a, s)
    if name == "show_network":
        G = graph.for_role(r)
        i = graph.resolve(G, a["focus"])
        if not i:
            return {"error": f"No entity matches {a['focus']!r} for this role."}
        s.figures.append({"kind": "network", "focus": i, "hops": max(1, min(int(a.get("hops", 2)), 3)), "title": a["title"]})
        return {"ok": True, "focus": graph.disp(G, i), "figure": len(s.figures)}
    if name == "respond":
        s.final = normalise_answer(a)
        return {"ok": True}
    return {"error": f"Unknown tool {name}"}


def _as_list(v):
    """Models sometimes send a list as JSON text; accept both."""
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            return [v] if v.strip() else []
    if isinstance(v, dict):
        v = [v]
    return v if isinstance(v, list) else []


def normalise_answer(a: dict) -> dict:
    a = dict(a or {})
    stm = []
    for x in _as_list(a.get("statements")):
        if isinstance(x, str):
            x = {"text": x, "label": "AI interpretation", "evidence_ids": []}
        if isinstance(x, dict) and x.get("text"):
            ids = x.get("evidence_ids", [])
            ids = [i.strip() for i in ids.replace(";", ",").split(",")] if isinstance(ids, str) else list(ids or [])
            stm.append({"text": str(x["text"]), "label": x.get("label") or "AI interpretation",
                        "evidence_ids": [str(i) for i in ids if str(i).strip()]})
    a["statements"] = stm
    a["followups"] = [str(f) for f in _as_list(a.get("followups")) if str(f).strip()]
    for k in ("answer_markdown", "limitations", "clarifying_question"):
        if a.get(k) is not None and not isinstance(a[k], str):
            a[k] = str(a[k])
    return a


def _make_chart(a, s):
    ev = s.ledger.items.get(a["evidence_id"])
    if not ev or not isinstance(ev.data, pd.DataFrame) or ev.data.empty:
        return {"error": "That evidence item has no table to chart."}
    cols = list(ev.data.columns)
    missing = [c for c in (a["x"], a["y"], a.get("series")) if c and c not in cols]
    if missing:
        return {"error": f"Unknown column(s) {missing}. Available: {cols}"}
    if not pd.api.types.is_numeric_dtype(ev.data[a["y"]]):
        return {"error": f"Column {a['y']} is not numeric."}
    s.figures.append({**a, "kind": a["kind"]})
    return {"ok": True, "figure": len(s.figures)}


def _routes(a, s):
    mk = s.role.market_sql("e.country")
    legs = query("SELECT l.*, sh.event_key, e.country AS dest, e.event_date FROM routing_leg l "
                 "JOIN shipment sh USING (shipment_id) JOIN event e USING (event_key)" + (f" WHERE {mk}" if mk else ""))
    legs["place"] = legs.location.fillna(legs.country)
    seq = (legs.sort_values("leg_seq").groupby("shipment_id")
           .agg(route=("place", lambda x: " > ".join(dict.fromkeys(x))), destination=("dest", "first"),
                date=("event_date", "first"), origin=("record_origin", "first"),
                source=("source_file", "first")).reset_index())
    carriers = query("SELECT shipment_id, string_agg(DISTINCT organization, ', ') AS carriers FROM party "
                     "WHERE organization_role = 'Carrier' GROUP BY 1")
    seq = seq.merge(carriers, on="shipment_id", how="left")
    if a.get("destination_market"):
        seq = seq[seq.destination == a["destination_market"]]
    if a.get("via_location"):
        seq = seq[seq.route.str.contains(a["via_location"])]
    if a.get("since_year"):
        seq = seq[seq.date.dt.year >= a["since_year"]]
    out = (seq.groupby(["route", "destination"]).agg(shipments=("shipment_id", "nunique"), first_seen=("date", "min"),
           last_seen=("date", "max"), carriers=("carriers", lambda x: ", ".join(sorted({c for v in x.dropna() for c in v.split(', ')}))),
           data_origin=("origin", lambda x: ", ".join(sorted(set(x))))).reset_index().sort_values("shipments", ascending=False))
    cutoff = legs.event_date.max() - pd.Timedelta(days=548)
    out["new_route"] = out.first_seen >= cutoff
    out["first_seen"], out["last_seen"] = out.first_seen.dt.date.astype(str), out.last_seen.dt.date.astype(str)
    note = "Client routing points are masked to one country and have no recorded order; their order is derived."
    eid = s.ledger.add("route_patterns", "Route analysis", out, note=note,
                       row_origin=legs.record_origin.value_counts().to_dict(),
                       lineage={"view": "shipment", "key": "shipment_id",
                                "where": [f"shipment_id IN ({', '.join(repr(x) for x in seq.shipment_id)})"] if len(seq) else ["1=0"], "params": []})
    return {"evidence_id": eid, "data": preview(out, 15), "note": note}


def _footprint(grp, s):
    mk = s.role.market_sql("country")
    f = f" AND {mk}" if mk else ""
    ev = query(f"SELECT country AS market, year, count(DISTINCT event_key) AS events, count(DISTINCT sample_key) AS samples "
               f"FROM v_sample WHERE cf_group = ?{f} GROUP BY 1, 2", [grp])
    sv = query(f"SELECT market, year, count(*) AS survey_packs FROM v_survey WHERE cf_group = ?{f.replace('country', 'market')} GROUP BY 1, 2", [grp])
    attrs = query("SELECT cf_origin_country, cf_status, cf_type, brand, record_origin, count(*) n FROM sample "
                  "WHERE cf_group = ? GROUP BY ALL ORDER BY n DESC", [grp])
    df = ev.merge(sv, on=["market", "year"], how="outer").fillna(0).sort_values(["year", "market"])
    note = "A CF Group links products to a common production source; it does not show that seizures were shipped by the same people."
    eid = s.ledger.add("cf_group_footprint", f"CF Group footprint: {grp}", df, attributes=preview(attrs, 10), note=note,
                       row_origin=attrs.groupby("record_origin").n.sum().to_dict(),
                       lineage={"view": "v_sample", "key": "sample_key", "where": ["cf_group = ?"] + ([mk] if mk else []), "params": [grp]})
    return {"evidence_id": eid, "data": preview(df), "group_attributes": preview(attrs, 10), "note": note}


def _case_brief(focus, G, s):
    p = graph.entity_profile(G, focus)
    if not p.get("found"):
        return p
    sub = graph.neighbourhood(G, p["id"], hops=3, max_nodes=150)
    rv = graph.review_items(G, set(sub.nodes))
    gaps = []
    evs = [n for n in sub.nodes if G.nodes[n].get("label") == "Event"]
    if evs:
        d = query(f"SELECT cf_group, location, quantity FROM event WHERE event_key IN ({', '.join('?' for _ in evs)})", evs)
        for col, what in [("cf_group", "a CF Group"), ("location", "a location"), ("quantity", "a quantity")]:
            if (miss := int(d[col].isna().sum())):
                gaps.append(f"{miss} of {len(d)} related events have no {what} recorded.")
    if not s.role.case_platform:
        gaps.append("Case-platform information is not available to this role.")
    docs = sorted({n for n in sub.nodes if G.nodes[n].get("label") == "Document"})
    brief = {"focus": p["display"], "event_count": p["event_count"], "documents": docs,
             "connections_needing_review": rv["needs_review"][:12], "missing_evidence": rv["missing_evidence"] + gaps}
    eid = s.ledger.add("case_brief", f"Case brief: {focus}", brief, graph_store=graph.backend_name())
    return {"evidence_id": eid, **brief}
