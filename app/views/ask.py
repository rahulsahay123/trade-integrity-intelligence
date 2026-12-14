"""Ask the data. MOCK-UP: shows the layout with a pre-computed example answer whose evidence and checks
are real. The live assistant is connected in Step 8."""
import streamlit as st
import ui
from tii.config import max_questions
from tii.tools import Session, execute
from views.common import role

PERSONAS = {
    "Research analyst": ["Where are indicators changing most, and which markets and brands drive it?",
                         "Do survey and enforcement data tell the same story for Country_051?",
                         "Is there enough evidence to assess Country_054 in 2028?"],
    "Forensic expert": ["Where does Counterfeit Group Group_001 appear in surveys and seizures?",
                        "What does the forensic report say about Group_001, and does it match the records?",
                        "Which Counterfeit Groups are spreading to new markets?"],
    "Investigator": ["Which organisations recur across seizures, and do any match case records?",
                     "How is Kaspar Venn connected to Selmar Distribution?",
                     "Give me a case brief for Group_001."],
}


@st.cache_data(show_spinner=False)
def example(role_key):
    from tii.security import ROLES
    s = Session(ROLES[role_key])
    execute("find_changes", {"metric": "survey_counterfeit_share", "by": "market", "filters": {"brand": "Brand_008"}}, s)
    c = execute("compare_sources", {"market": "Country_051", "brand": "Brand_008"}, s)
    stm = s.ledger.verify([
        {"text": "Counterfeit share of Brand_008 in Country_051 rose from 4.6% to 34.6%, up 30 percentage points.", "label": "Calculated result", "evidence_ids": ["E1"]},
        {"text": f"Survey and enforcement correspond: {c['verdict'].split(':')[-1].strip()}.", "label": "Calculated result", "evidence_ids": ["E2"]},
        {"text": "The rise is most likely supplied through a single production source.", "label": "AI interpretation", "evidence_ids": ["E2"]}])
    ev = [{"id": e.eid, "step": e.step, "origin": e.detail.get("row_origin"), "sql": e.detail.get("sql")} for e in s.ledger.items.values()]
    return stm, ev


def render():
    r = role()
    used = st.session_state.get("questions_used", 0)
    ui.page_header("Ask the data", "Ask in plain language; every statement comes back labelled, checked and traceable",
                   "Preview of the layout. The live assistant is connected in the next step.")
    a, b = st.columns([3, 1])
    persona = a.radio("I am a", list(PERSONAS), horizontal=True, key="persona")
    b.markdown(f"<div class='tii-kpi'><div class='l'>Questions this session</div><div class='v'>{used} / {max_questions()}</div></div>",
               unsafe_allow_html=True)
    st.caption("Suggested questions")
    for col, q in zip(st.columns(3), PERSONAS[persona]):
        col.button(q, key=f"s_{q}", width="stretch", disabled=True)
    pending = st.session_state.pop("pending_question", None)
    if pending:
        st.info(f"Question received from another page: **{pending}**. It will be answered once the assistant is connected.")
    st.markdown("---")
    with st.chat_message("user", avatar=":material/person:"):
        st.markdown("Where is counterfeit Brand_008 growing, and does enforcement back it up?")
    stm, ev = example(r.key)
    with st.chat_message("assistant", avatar=":material/insights:"):
        st.markdown("**Kestland (Country_051)** shows the largest rise: counterfeit Regent Blue went from about 5% to 35% of its "
                    "packs between 2028 and 2032, and seizures rose in step. *(Example answer: layout preview.)*")
        with st.container(border=True):
            st.caption("How each statement is supported")
            for s_ in stm:
                st.markdown(f"{ui.chip(s_['label'])}{s_['text']} &nbsp; <span class='tii-pill'>{', '.join(s_['evidence_ids'])}</span> "
                            f"{ui.check_badge(s_['check'])}", unsafe_allow_html=True)
        with st.expander(f"Evidence and source records ({len(ev)} items)"):
            for e in ev:
                st.markdown(f"**{e['id']} · {e['step']}**")
                if e["origin"]:
                    st.caption("Records used by origin: " + ", ".join(f"{k}: {v:,}" for k, v in e["origin"].items()))
                if e["sql"]:
                    st.code(e["sql"], language="sql")
        st.caption("Suggested next questions")
        for col, q in zip(st.columns(3), ["Which Counterfeit Group is behind it?", "How does it reach Country_051?", "Who carries it?"]):
            col.button(q, key=f"f_{q}", width="stretch", disabled=True)
    st.chat_input("Ask about markets, brands, Counterfeit Groups, routes, entities or cases", disabled=True)
    ui.footer()
