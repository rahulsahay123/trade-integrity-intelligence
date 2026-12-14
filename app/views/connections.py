import pandas as pd
import streamlit as st
import ui
from tii import graph
from views.common import role, L, ask, names_on


def render():
    r = role()
    G = graph.for_role(r)
    ui.page_header("Connections", "See who and what connects across enforcement records, documents and cases",
                   "Solid lines come from records; dotted lines are proposed links awaiting expert review.")
    picks = ["Organization_023", "Group_001", "PER-001", "CIP-E-003", "Location_004", "Organization_013"]
    picks = [p for p in picks if p in G]
    a, b, c = st.columns([3, 3, 1])
    ref = a.selectbox("Start from", picks, format_func=lambda p: L(p) if not p.startswith(("PER", "CIP")) else G.nodes[p].get("name", p), key="g_ref")
    free = b.text_input("Or search any code or name", "", key="g_free")
    hops = c.slider("Steps", 1, 3, 2, key="g_hops")
    focus = graph.resolve(G, free) if free else ref
    if not focus:
        st.warning("Not found, or not visible to your role.")
        return
    sub = graph.neighbourhood(G, focus, hops=hops, max_nodes=70)
    st.plotly_chart(ui.network_figure(sub, focus, use_names=names_on()), width="stretch", key="net")
    ui.source("knowledge graph built from client extract, synthetic records, document mentions and simulated case data; "
              "event and shipment nodes are folded into the links between entities")
    p = graph.entity_profile(G, focus)
    rv = graph.review_items(G, set(sub.nodes))
    c1, c2, c3 = st.columns(3)
    with c1:
        ui.card("Profile", p["display"], f"{p['event_count']} linked events<br>" +
                "<br>".join(f"{k.replace('_', ' ').lower()}: {v['count']}" for k, v in p["connections"].items()))
    with c2:
        ui.card("Needs expert review", f"{len(rv['needs_review'])} proposed links", "<br>".join(f"• {x}" for x in rv["needs_review"][:6]) or "None nearby")
    with c3:
        ui.card("Missing evidence", f"{len(rv['missing_evidence'])} gaps", "<br>".join(f"• {x}" for x in rv["missing_evidence"][:6]) or "None nearby")
    if p["recent_events"]:
        ui.show_data(pd.DataFrame(p["recent_events"]), "ev", "Recent linked events with source file and row")
    if st.button("Ask the assistant about this entity", key="g_ask"):
        ask(f"Tell me everything we know about {focus}, what needs review and what is missing.")
    ui.footer()
