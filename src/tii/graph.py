"""Knowledge graph: built from the data model, stored in Neo4j, mirrored locally.

- graph_frames() builds node and edge tables from the data model and the document mentions.
- sync_neo4j() loads them into Neo4j when the stored version differs (first start, or data changed).
- graph() returns the graph for analysis: read from Neo4j when connected, else built locally.
  Both paths use the same frames, so answers are identical.
Every node and relationship carries its origin; links proposed by matching or AI extraction
carry review_status = "Pending review".
"""
from __future__ import annotations
import hashlib
import re
from functools import lru_cache
import networkx as nx
import pandas as pd
from .config import secret
from .model import query, names
from .security import Role

SUFFIXES = {"ltd", "limited", "co", "company", "inc", "llc", "fze", "gmbh", "sa", "bv", "plc"}


def _norm_org(n):
    return " ".join(t for t in re.sub(r"[^a-z0-9 ]", " ", str(n).lower()).split() if t not in SUFFIXES)


def _person_key(n):
    t = re.sub(r"[^a-z ]", " ", str(n).lower()).split()
    return (t[0][0], t[-1]) if len(t) >= 2 else None


def _clean(d):
    out = {}
    for k, v in d.items():
        if v is None or v == "" or (isinstance(v, float) and pd.isna(v)):
            continue
        out[k] = int(v) if isinstance(v, float) and v.is_integer() and k in ("page", "leg_seq", "pages") else v
    return out


def graph_frames() -> tuple[pd.DataFrame, pd.DataFrame]:
    nm = names()
    nodes, edges = {}, []

    def node(i, label, name=None, origin=None, **p):
        i = str(i)
        if i not in nodes:
            nodes[i] = _clean(dict(id=i, label=label, name=str(name or i), display_name=nm.get(i), origin=origin, **p))

    def edge(s, t, typ, origin, **p):
        edges.append(_clean(dict(src=str(s), dst=str(t), type=typ, origin=origin, **p)))

    ev = query("SELECT event_key, event_ref, event_type, event_date, country, location, cf_group, quantity, "
               "record_origin, source_file, source_row FROM event")
    for r in ev.itertuples():
        node(r.event_key, "Event", r.event_ref, r.record_origin, event_type=r.event_type, date=str(r.event_date.date()),
             country=r.country, source_file=r.source_file, source_row=r.source_row)
        if pd.notna(r.country):
            node(r.country, "Country"); edge(r.event_key, r.country, "OCCURRED_IN", r.record_origin)
        if pd.notna(r.location):
            node(r.location, "Location"); edge(r.event_key, r.location, "AT_LOCATION", r.record_origin)
        if pd.notna(r.cf_group):
            node(r.cf_group, "CFGroup"); edge(r.event_key, r.cf_group, "LINKED_TO_GROUP", r.record_origin)
    sm = query("SELECT event_key, brand, cf_group, cf_origin_country, cf_status, record_origin FROM sample")
    for r in sm.dropna(subset=["brand"]).drop_duplicates(["event_key", "brand"]).itertuples():
        node(r.brand, "Brand"); edge(r.event_key, r.brand, "INVOLVED_BRAND", r.record_origin)
    for r in sm.dropna(subset=["cf_group"]).drop_duplicates(["event_key", "cf_group"]).itertuples():
        node(r.cf_group, "CFGroup"); edge(r.event_key, r.cf_group, "LINKED_TO_GROUP", r.record_origin)
    cl = sm[sm.record_origin == "client extract"].dropna(subset=["cf_group", "cf_origin_country"])
    for g, d in cl.groupby("cf_group"):
        node(d.cf_origin_country.mode().iloc[0], "Country")
        edge(g, d.cf_origin_country.mode().iloc[0], "SUSPECTED_ORIGIN", "client extract")
    sh = query("SELECT shipment_id, event_key, transport_type, record_origin FROM shipment")
    for r in sh.itertuples():
        node(r.shipment_id, "Shipment", r.shipment_id, r.record_origin, transport_type=r.transport_type)
        edge(r.event_key, r.shipment_id, "HAS_SHIPMENT", r.record_origin)
    for r in query("SELECT * FROM routing_leg WHERE location IS NOT NULL").itertuples():
        node(r.location, "Location")
        edge(r.shipment_id, r.location, "ROUTED_VIA", r.record_origin, leg_seq=int(r.leg_seq) if pd.notna(r.leg_seq) else None,
             routing_type=r.routing_type, country=r.country)
    for r in query("SELECT * FROM party WHERE organization IS NOT NULL").itertuples():
        node(r.organization, "Organization")
        edge(r.shipment_id, r.organization, "HAS_PARTY", r.record_origin, role=r.organization_role)
    pe = query("SELECT * FROM person")
    for r in pe.itertuples():
        node(r.person_id, "Person", r.person_name, r.record_origin)
    for r in query("SELECT * FROM event_person").itertuples():
        edge(r.person_id, r.event_key, "INVOLVED_IN", r.record_origin, role=r.role)
    ent = query("SELECT * FROM cip_entity")
    for r in query("SELECT * FROM cip_case").itertuples():
        node(r.case_id, "Case", r.case_title, r.record_origin, status=r.case_status)
    for r in ent.itertuples():
        node(r.entity_id, "CaseEntity", r.entity_name, r.record_origin, entity_type=r.entity_type, status=r.status)
        edge(r.case_id, r.entity_id, "HAS_ENTITY", r.record_origin)
    for r in query("SELECT * FROM cip_relationship").itertuples():
        edge(r.entity_a_id, r.entity_b_id, "CASE_RELATIONSHIP", r.record_origin, relationship=r.relationship_type,
             relationship_id=r.relationship_id, confidence=r.confidence, evidence_ref=r.evidence_ref, status=r.status)
    # rule-based matches between case-platform entities and enforcement records
    orgs = {o: nm.get(o, o) for o in query("SELECT DISTINCT organization FROM party WHERE organization IS NOT NULL").organization}
    org_ix = {_norm_org(v): k for k, v in orgs.items()}
    for r in ent.itertuples():
        if r.entity_type == "Organization" and _norm_org(r.entity_name) in org_ix:
            tgt = org_ix[_norm_org(r.entity_name)]
            exact = r.entity_name.lower() == orgs[tgt].lower()
            edge(r.entity_id, tgt, "POSSIBLE_MATCH", "rule-based match", method="exact name" if exact else
                 "name normalisation (legal suffix removed)", confidence="High" if exact else "Medium",
                 review_status="Pending review")
        if r.entity_type == "Person":
            for p in pe.itertuples():
                if _person_key(r.entity_name) == _person_key(p.person_name):
                    edge(r.entity_id, p.person_id, "POSSIBLE_MATCH", "rule-based match", method="initial and surname",
                         confidence="Medium", review_status="Pending review")
    # documents
    by_name = {n.lower(): i for i, n in zip(ent.entity_id, ent.entity_name)}
    for r in query("SELECT * FROM document_register").itertuples():
        node(r.doc_id, "Document", r.doc_id, r.record_origin, file_name=r.file_name, pages=int(r.pages), doc_type=r.doc_type)
        nodes[r.doc_id]["display_name"] = r.doc_type
        for key, label in [(r.event_key, "Event"), (r.shipment_id, "Shipment"), (r.case_id, "Case"), (r.cf_group, "CFGroup")]:
            if key and key in nodes:
                edge(r.doc_id, key, "DESCRIBES", "document register")
    for r in query("SELECT * FROM document_mention").itertuples():
        tgt = r.linked_code or by_name.get(r.mention.lower())
        if tgt and tgt in nodes:
            edge(r.doc_id, tgt, "MENTIONS", r.label, page=int(r.page), passage=r.passage, relation=r.relation,
                 review_status=r.review_status)
    for i, n in nodes.items():                     # fill labels for code-only nodes
        n.setdefault("origin", "reference")
    return pd.DataFrame(nodes.values()), pd.DataFrame(edges)


def frames_version() -> str:
    n, e = graph_frames()
    return hashlib.sha256((n.to_csv(index=False) + e.to_csv(index=False)).encode()).hexdigest()[:16]


# ------------------------------------------------------------------ Neo4j
def neo4j_driver():
    uri, pw = secret("NEO4J_URI"), secret("NEO4J_PASSWORD")
    if not (uri and pw):
        return None
    from neo4j import GraphDatabase
    return GraphDatabase.driver(uri, auth=(secret("NEO4J_USERNAME", "neo4j"), pw))


def sync_neo4j(force: bool = False) -> str:
    """Load the graph into Neo4j if its stored version differs. Returns a status message."""
    drv = neo4j_driver()
    if not drv:
        return "Neo4j not configured; using the local graph."
    nodes, edges = graph_frames()
    version = hashlib.sha256((nodes.to_csv(index=False) + edges.to_csv(index=False)).encode()).hexdigest()[:16]
    with drv.session() as s:
        rec = s.run("MATCH (m:TiiMeta {key: 'graph'}) RETURN m.version AS v").single()
        if rec and rec["v"] == version and not force:
            drv.close()
            return f"Neo4j graph is current (version {version})."
        s.run("MATCH (n:TiiNode) DETACH DELETE n")
        s.run("CREATE CONSTRAINT tii_id IF NOT EXISTS FOR (n:TiiNode) REQUIRE n.id IS UNIQUE")
        for label, df in nodes.groupby("label"):
            rows = [_clean(r) for r in df.drop(columns=["label"]).to_dict("records")]
            s.run(f"UNWIND $rows AS r CREATE (n:TiiNode:{label}) SET n = r", rows=rows)
        for typ, df in edges.groupby("type"):
            rows = [{"s": r["src"], "t": r["dst"], "p": _clean({k: v for k, v in r.items() if k not in ("src", "dst", "type")})}
                    for r in df.to_dict("records")]
            for i in range(0, len(rows), 1000):
                s.run(f"UNWIND $rows AS r MATCH (a:TiiNode {{id: r.s}}), (b:TiiNode {{id: r.t}}) "
                      f"CREATE (a)-[x:{typ}]->(b) SET x = r.p", rows=rows[i:i + 1000])
        s.run("MERGE (m:TiiMeta {key: 'graph'}) SET m.version = $v, m.loaded_at = datetime()", v=version)
    drv.close()
    return f"Neo4j graph loaded: {len(nodes)} nodes, {len(edges)} relationships (version {version})."


def _from_neo4j() -> nx.MultiDiGraph:
    drv = neo4j_driver()
    G = nx.MultiDiGraph()
    with drv.session() as s:
        for r in s.run("MATCH (n:TiiNode) RETURN labels(n) AS l, properties(n) AS p"):
            lab = [x for x in r["l"] if x != "TiiNode"][0]
            G.add_node(r["p"]["id"], **{**r["p"], "label": lab})
        for r in s.run("MATCH (a:TiiNode)-[x]->(b:TiiNode) RETURN a.id AS s, b.id AS t, type(x) AS type, properties(x) AS p"):
            G.add_edge(r["s"], r["t"], **{**r["p"], "type": r["type"]})
    drv.close()
    return G


def _from_frames() -> nx.MultiDiGraph:
    n, e = graph_frames()
    G = nx.MultiDiGraph()
    for r in n.to_dict("records"):
        G.add_node(r["id"], **_clean(r))
    for r in e.to_dict("records"):
        G.add_edge(r["src"], r["dst"], **_clean({k: v for k, v in r.items() if k not in ("src", "dst")}))
    return G


STATUS = {"backend": "local"}


@lru_cache(maxsize=1)
def graph() -> nx.MultiDiGraph:
    if neo4j_driver():
        try:
            sync_neo4j()
            G = _from_neo4j()
            STATUS["backend"] = "Neo4j"
            return G
        except Exception as exc:          # a paused or unreachable database never breaks the app
            STATUS["error"] = str(exc)[:200]
    STATUS["backend"] = "local"
    return _from_frames()


def backend_name() -> str:
    return "Neo4j AuraDB" if STATUS.get("backend") == "Neo4j" else "Local graph (same data as Neo4j)"


def for_role(role: Role | None) -> nx.MultiDiGraph:
    G = graph()
    if not role or (not role.markets and role.case_platform):
        return G
    keep = []
    for i, d in G.nodes(data=True):
        if not role.case_platform and (d.get("label") in ("Case", "CaseEntity") or str(d.get("origin", "")).startswith("simulated")):
            continue
        if role.markets and d.get("label") == "Event" and d.get("country") not in role.markets:
            continue
        keep.append(i)
    return G.subgraph(keep).copy()


# ------------------------------------------------------------------ patterns
def resolve(G, ref: str):
    if ref in G:
        return ref
    r = ref.strip().lower()
    for i, d in G.nodes(data=True):
        if r in (i.lower(), str(d.get("name", "")).lower(), str(d.get("display_name") or "").lower()):
            return i
    for i, d in G.nodes(data=True):
        if r and (r in str(d.get("name", "")).lower() or r in str(d.get("display_name") or "").lower()):
            return i
    return None


def disp(G, i):
    d = G.nodes[i]
    if d.get("display_name"):
        return f"{i} ({d['display_name']})"
    return d.get("name", i) if d.get("label") in ("Person", "CaseEntity", "Case") else i


def _events_of(G, i):
    """Events connected to a node directly or through a shipment."""
    out = set()
    for u, v in list(G.in_edges(i)) + list(G.out_edges(i)):
        o = v if u == i else u
        lab = G.nodes[o].get("label")
        if lab == "Event":
            out.add(o)
        elif lab == "Shipment":
            out |= {x for x, _ in G.in_edges(o) if G.nodes[x].get("label") == "Event"}
    return out


def recurring_entities(G, kind="Organization", min_events=2, market=None, top=15) -> pd.DataFrame:
    rows = []
    for i, d in G.nodes(data=True):
        if d.get("label") != kind:
            continue
        evs = {e for e in _events_of(G, i) if not market or G.nodes[e].get("country") == market}
        if len(evs) < min_events:
            continue
        roles = {e.get("role") for _, _, e in G.in_edges(i, data=True) if e.get("role")}
        roles |= {e.get("role") for _, _, e in G.out_edges(i, data=True) if e.get("role")}
        dates = sorted(G.nodes[e].get("date", "") for e in evs)
        matches = [f"{u} '{G.nodes[u].get('name')}' ({e.get('method')}, {e.get('confidence')}, pending review)"
                   for u, _, e in G.in_edges(i, data=True) if e.get("type") == "POSSIBLE_MATCH"]
        docs = sorted({u for u, _, e in G.in_edges(i, data=True) if e.get("type") == "MENTIONS"})
        rows.append(dict(entity=disp(G, i), entity_id=i, events=len(evs), roles=", ".join(sorted(roles)),
                         countries=", ".join(sorted({G.nodes[e].get("country") for e in evs if G.nodes[e].get("country")})),
                         first_seen=dates[0], last_seen=dates[-1], case_platform_matches="; ".join(matches) or "none",
                         documents=", ".join(docs) or "none",
                         data_origin=", ".join(sorted({G.nodes[e].get("origin") for e in evs}))))
    df = pd.DataFrame(rows)
    return df.sort_values("events", ascending=False).head(top).reset_index(drop=True) if len(df) else df


def entity_profile(G, ref, max_items=10) -> dict:
    i = resolve(G, ref)
    if not i:
        return {"found": False, "message": f"No entity matching '{ref}' is visible to this role."}
    conns = {}
    for u, v, e in list(G.out_edges(i, data=True)) + list(G.in_edges(i, data=True)):
        o = v if u == i else u
        conns.setdefault(e["type"], []).append(_clean({"id": o, "label": G.nodes[o].get("label"), "display": disp(G, o),
                                                        **{k: e.get(k) for k in ("role", "relationship", "confidence", "method",
                                                                                  "review_status", "evidence_ref", "page", "passage")}}))
    evs = sorted(_events_of(G, i), key=lambda x: G.nodes[x].get("date", ""))
    return {"found": True, "id": i, "display": disp(G, i), "attributes": dict(G.nodes[i]),
            "connections": {k: {"count": len(v), "items": v[:max_items]} for k, v in conns.items()},
            "event_count": len(evs),
            "recent_events": [{"event": e, **{k: G.nodes[e].get(k) for k in ("date", "event_type", "country", "origin",
                                                                              "source_file", "source_row")}} for e in evs[-max_items:]]}


def find_path(G, a, b) -> dict:
    s, t = resolve(G, a), resolve(G, b)
    if not (s and t):
        return {"found": False, "message": "One of the entities is not visible to this role."}
    hubs = {n for n, d in G.nodes(data=True) if d.get("label") in ("Case", "Country", "Brand") and n not in (s, t)}
    view = nx.subgraph_view(G.to_undirected(as_view=True), filter_node=lambda n: n not in hubs)
    try:
        p = nx.shortest_path(view, s, t)
    except nx.NetworkXNoPath:
        return {"found": False, "message": f"No connection between {s} and {t} in the data this role can see."}
    hops = []
    for x, y in zip(p, p[1:]):
        e = list((G.get_edge_data(x, y) or G.get_edge_data(y, x)).values())[0]
        hops.append(_clean({"from": disp(G, x), "relationship": e.get("type"), "to": disp(G, y), "origin": e.get("origin"),
                            "confidence": e.get("confidence"), "review_status": e.get("review_status"),
                            "evidence_ref": e.get("evidence_ref"), "page": e.get("page"), "passage": e.get("passage")}))
    return {"found": True, "hops": hops, "length": len(hops)}


def review_items(G, focus: set | None = None) -> dict:
    review, missing = [], []
    for u, v, e in G.edges(data=True):
        if focus and u not in focus and v not in focus:
            continue
        t = e.get("type")
        if t == "POSSIBLE_MATCH":
            review.append(f"Proposed match: {disp(G, u)} = {disp(G, v)} ({e.get('method')}, {e.get('confidence')})")
        elif t == "MENTIONS" and e.get("review_status") == "Pending review" and G.nodes[v].get("label") != "CFGroup":
            review.append(f"AI-extracted from {u} p.{e.get('page')}: {disp(G, v)}, {e.get('relation')}")
        elif t == "CASE_RELATIONSHIP":
            line = f"{G.nodes[u].get('name')} {str(e.get('relationship', '')).replace('_', ' ')} {G.nodes[v].get('name')} ({e.get('relationship_id')}, confidence {e.get('confidence')})"
            if not e.get("evidence_ref"):
                missing.append(f"No evidence recorded: {line}")
            elif e.get("confidence") == "Low":
                review.append(f"Weak evidence ({e.get('evidence_ref')}): {line}")
    return {"needs_review": review, "missing_evidence": missing}


def neighbourhood(G, ref, hops=2, max_nodes=80):
    i = resolve(G, ref)
    if not i:
        return None
    U = G.to_undirected(as_view=True)
    keep, frontier = {i}, {i}
    for _ in range(hops):
        frontier = {m for n in frontier for m in U.neighbors(n)} - keep
        keep |= frontier
    if len(keep) > max_nodes:
        non_ev = [n for n in keep if G.nodes[n].get("label") not in ("Event", "Shipment")]
        ev = sorted([n for n in keep if G.nodes[n].get("label") in ("Event", "Shipment")],
                    key=lambda n: G.nodes[n].get("date", ""), reverse=True)
        keep = set(non_ev[: max_nodes // 2] + ev[: max_nodes // 2]) | {i}
    return G.subgraph(keep).copy()


# ------------------------------------------------------------------ audit log in Neo4j
def write_audit(entry: dict) -> bool:
    drv = neo4j_driver()
    if not drv:
        return False
    try:
        with drv.session() as s:
            s.run("CREATE (a:TiiAudit) SET a = $p", p=_clean({k: (v if isinstance(v, (str, int, float, bool)) else str(v))
                                                             for k, v in entry.items()}))
        return True
    except Exception:
        return False
    finally:
        drv.close()
