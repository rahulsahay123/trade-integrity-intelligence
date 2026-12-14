import streamlit as st
import ui
from tii import semantic, graph
from tii.model import query
from tii.tools import Session, execute
from views.common import role, L, ask


@st.cache_data(show_spinner=False)
def facts(role_key: str):
    from tii.security import ROLES
    r = ROLES[role_key]
    s = Session(r)
    ch = execute("find_changes", {"metric": "survey_counterfeit_share", "by": "market", "filters": {"brand": "Brand_008"}}, s)
    top = ch["data"][0]
    cols = list(top)
    rt = execute("route_patterns", {"via_location": "Location_004"}, s)["data"]
    rec = graph.recurring_entities(graph.for_role(r), "Organization", 10)
    blind = semantic.compare_sources("Country_018", role=r)[1] if not r.markets else None
    k = query("SELECT (SELECT count(*) FROM event) ev, (SELECT count(*) FROM event WHERE record_origin='client extract') evc, "
              "(SELECT count(*) FROM survey_pack) sv, (SELECT count(*) FROM document_register) docs, "
              "(SELECT count(*) FROM dq_issue WHERE action='Flagged for review') dq").iloc[0]
    return {"top": top, "first": top[cols[1]], "last": top[cols[2]], "periods": [c.split()[-1] for c in cols[1:3]],
            "route": rt[0] if rt else None, "rec": rec.iloc[0].to_dict() if len(rec) else None,
            "blind": blind, "k": k.to_dict()}


def render():
    f = facts(role().key)
    t = f["top"]
    ui.page_header("Executive summary",
                   f"Counterfeit {L('Brand_008')} has risen from {f['first']:.0%} to {f['last']:.0%} of its packs in "
                   f"{L(t['market'])}, carried by a new sea route",
                   "Four signals stand out when survey, enforcement, document and case data are read together.")
    k = f["k"]
    ui.kpis([("Enforcement events", f"{int(k['ev']):,}", f"{int(k['evc'])} from the client extract"),
             ("Survey packs", f"{int(k['sv']):,}", "synthetic survey waves, 2028 to 2032"),
             ("Documents linked", f"{int(k['docs'])}", "reports, transport papers, case notes"),
             ("Data issues to review", f"{int(k['dq'])}", "flagged by 23 quality rules")])
    st.markdown("#### What the data shows")
    cards = [("1 · Material change", f"Counterfeit {L('Brand_008')} up {(f['last'] - f['first']) * 100:.0f} points in {L(t['market'])}",
              f"Largest rise of any market between {f['periods'][0]} and {f['periods'][1]}. Enforcement rose in step.",
              "Where is counterfeit Brand_008 growing, and does enforcement back it up?")]
    if f["blind"]:
        cards.append(("2 · Blind spot", f"{L('Country_018')}: market up, enforcement flat",
                      " ".join(f["blind"]["reasons"][:1]) + " About one enforcement event a year.",
                      "Compare survey and enforcement data for Country_018. Is there an enforcement blind spot?"))
    if f["route"]:
        cards.append(("3 · Emerging route", f"{int(f['route']['shipments'])} shipments via {L('Location_004')} since {f['route']['first_seen'][:7]}",
                      f"Route {f['route']['route'].replace('>', '→')}; none before. Main carrier {L('Organization_023')}.",
                      "Which new shipment routes have appeared into Country_051, and who carries them?"))
    if f["rec"]:
        cards.append(("4 · Recurring entity", f"{f['rec']['entity']} in {int(f['rec']['events'])} events",
                      "A near-identical name appears in an open case, and two documents mention it. The match awaits expert review.",
                      "Which organisations recur across seizures, and do any match case records?"))
    for col, (kick, head, body, q) in zip(st.columns(len(cards)), cards):
        with col:
            ui.card(kick, head, body, min_height=235)
            if st.button("Explore with the assistant", key=f"x_{kick}", width="stretch"):
                ask(q)
    st.markdown("#### What we recommend")
    st.markdown(
        f"1. **Confirm the {L('Country_051')} surge with forensics** and add the {L('Location_004')} to {L('Location_002')} "
        "route to risk targeting.\n"
        f"2. **Test the {L('Country_018')} blind spot:** commission targeted test purchases and share the survey signal with enforcement partners.\n"
        "3. **Review proposed entity links before acting on them:** the matches are strong leads, not findings.\n"
        "4. **Close the data gaps that limit analysis:** quantity units, routing countries, and Counterfeit Groups recorded on non-counterfeit samples.")
    st.caption("Illustrative findings: the enforcement records are an anonymized client extract; survey data and the extended history are synthetic.")
    ui.footer()
