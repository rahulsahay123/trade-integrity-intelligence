import pandas as pd
import streamlit as st
import ui
from tii import semantic, graph
from tii.tools import Session, execute
from views.common import role, L, ask, names_on


def so_what(text):
    st.markdown(f"<div class='tii-card' style='border-left-color:{ui.U['accent']}'><div class='k'>So what</div>"
                f"<div class='b'>{text}</div></div>", unsafe_allow_html=True)


def q1(r):
    df, ev = semantic.query_metrics(["survey_counterfeit_share"], ["half_year", "market"], {"brand": "Brand_008"}, role=r)
    df["market"] = df.market.map(L)
    first, last = df.half_year.min(), df.half_year.max()
    lead = df[df.half_year == last].sort_values("survey_counterfeit_share", ascending=False).iloc[0]
    st.markdown(f"##### Counterfeit {L('Brand_008')} reached {lead.survey_counterfeit_share:.0%} of packs in {lead.market} by {last}")
    top2 = df[df.half_year == last].sort_values("survey_counterfeit_share", ascending=False).market.head(2).tolist()
    st.plotly_chart(ui.line_chart(df, "half_year", "survey_counterfeit_share", "market", percent=True, highlight=top2),
                    width="stretch", key="q1")
    ui.source(f"Market Pack Survey (synthetic), {sum(ev['row_origin'].values()):,} packs of {L('Brand_008')}; counterfeit share by half-year")
    ui.show_data(df, "q1")
    so_what(f"The rise in {lead.market} is several times larger than in any other market. It started in 2030 and steepened from mid-2031.")
    if st.button("Ask the assistant why", key="ask_q1"):
        ask("Where is counterfeit Brand_008 growing, and what is driving it?")


def q2(r):
    rows = []
    for m, b, y in [("Country_051", "Brand_008", None), ("Country_009", "Brand_010", None), ("Country_018", None, None),
                    ("Country_054", None, 2028)]:
        if r.markets and m not in r.markets:
            continue
        d, e = semantic.compare_sources(m, b, year_from=y, year_to=y, role=r)
        rows.append({"Market": L(m), "Scope": (L(b) if b else "All brands") + (f", {y}" if y else ""),
                     "Verdict": e["verdict"], "Why": " ".join(e["reasons"]), "_df": d, "_m": m})
    st.markdown("##### Survey and enforcement agree in one market and diverge in two; one market has too little evidence")
    for row in rows:
        a, b = st.columns([2, 5])
        a.markdown(f"**{row['Market']}**  \n<span class='tii-pill'>{row['Scope']}</span>", unsafe_allow_html=True)
        b.markdown(ui.verdict_badge(row["Verdict"]) + f"<br><span style='font-size:13px;color:{ui.U['ink_secondary']}'>{row['Why']}</span>",
                   unsafe_allow_html=True)
    pick = st.selectbox("Compare survey and enforcement over time for", [x["Market"] for x in rows], key="q2pick")
    d = next(x for x in rows if x["Market"] == pick)["_df"]
    metric = [c for c in d.columns if c.startswith("survey_") and c != "survey_packs"][0]
    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f"**Survey: {ui.nice(metric).lower()}**")
        st.plotly_chart(ui.bar_chart(d, "half_year", metric, percent=True, height=280, colors={ui.nice(metric): ui.CAT[0]}),
                        width="stretch", key="q2a")
    with c2:
        st.markdown("**Enforcement: events with counterfeit samples**")
        st.plotly_chart(ui.bar_chart(d, "half_year", "events_with_counterfeit", height=280, colors={ui.nice("events_with_counterfeit"): ui.CAT[1]}),
                        width="stretch", key="q2b")
    ui.source("survey (synthetic) and enforcement records (client extract and synthetic), by half-year; rules are placeholders to tune")
    ui.show_data(d, "q2")
    so_what("Divergence is the useful signal: a transit hub explains many seizures with little local market presence, and a market "
            "rising without enforcement points to a blind spot.")
    if st.button("Ask the assistant about the blind spot", key="ask_q2"):
        ask("Compare survey and enforcement data for Country_018. Is there an enforcement blind spot?")


def q3(r):
    df = graph.recurring_entities(graph.for_role(r), "Organization", 5).head(8)
    st.markdown(f"##### {df.iloc[0].entity} appears in {int(df.iloc[0].events)} events, more than any other organisation")
    plot = df.assign(name=df.entity if names_on() else df.entity_id)[["name", "events"]]
    st.plotly_chart(ui.bar_chart(plot, "name", "events", horizontal=True, height=320), width="stretch", key="q3")
    ui.source("knowledge graph: organisations on shipments linked to events (client extract and synthetic)")
    ui.show_data(df[["entity", "events", "roles", "countries", "case_platform_matches", "documents", "data_origin"]], "q3")
    m = df[df.case_platform_matches != "none"]
    if len(m) and r.case_platform:
        so_what(f"{len(m)} of these organisations have a likely match in case records, found by name normalisation. "
                "These are leads for expert review, not established links.")
    else:
        so_what("Case records are not available to this role, so cross-source matches are hidden.")
    if st.button("Ask the assistant to trace the connections", key="ask_q3"):
        ask("How is Kaspar Venn connected to Selmar Distribution, and what evidence supports each link?")


def q4(r):
    s = Session(r)
    out = execute("route_patterns", {}, s)
    routes = pd.DataFrame(out["data"])
    new = routes[routes.new_route]
    if len(new):
        top = new.iloc[0]
        st.markdown(f"##### A new route, {top.route.replace('>', '→')}, appeared in {top.first_seen[:7]} with {int(top.shipments)} shipments since")
    show = routes[["route", "destination", "shipments", "first_seen", "last_seen", "carriers", "new_route"]].copy()
    show["route"] = show.route.str.replace(">", "→")
    if names_on():
        for c in ("destination",):
            show[c] = show[c].map(L)
    st.dataframe(show.head(10), hide_index=True, width="stretch", key="q4t",
                 column_config={"new_route": st.column_config.CheckboxColumn("New (last 18 months)")})
    ui.source("shipment routing points: synthetic ordered legs, plus client routing points with derived order")
    so_what(f"The new route links the suspected origin of {L('Group_001')} to the market where its counterfeits are rising. "
            "It is a candidate for risk targeting at the transshipment port.")
    if st.button("Ask the assistant about this route", key="ask_q4"):
        ask("Which new shipment routes have appeared into Country_051, and who carries them?")


def q5(r):
    s = Session(r)
    b = execute("case_brief", {"focus": "Group_001"}, s)
    st.markdown(f"##### For {b['focus']}: {b['event_count']} linked events and {len(b['documents'])} documents; "
                f"{len(b['connections_needing_review'])} links need review and {len(b['missing_evidence'])} gaps remain")
    c1, c2, c3 = st.columns(3)
    with c1:
        ui.card("Available", f"{b['event_count']} events · {len(b['documents'])} documents", "<br>".join(b["documents"]))
    with c2:
        ui.card("Needs expert review", f"{len(b['connections_needing_review'])} proposed links",
                "<br>".join(f"• {x}" for x in b["connections_needing_review"][:5]))
    with c3:
        ui.card("Missing evidence", f"{len(b['missing_evidence'])} gaps", "<br>".join(f"• {x}" for x in b["missing_evidence"][:5]))
    ui.source("knowledge graph, document mentions (AI-extracted, pending review) and case records (simulated)")
    if st.button("Ask the assistant for the full case brief", key="ask_q5"):
        ask("Give me a case brief for Group_001: what we know, what needs review, and what is missing.")


def render():
    r = role()
    ui.page_header("Findings", "Each business question, answered from the combined data with its evidence",
                   "Charts carry their source; every finding can be explored further with the assistant.")
    tabs = st.tabs(["1 · Change", "2 · Sources agree?", "3 · Recurring entities", "4 · Emerging routes", "5 · Case view"])
    for t, fn in zip(tabs, (q1, q2, q3, q4, q5)):
        with t:
            fn(r)
    ui.footer()
