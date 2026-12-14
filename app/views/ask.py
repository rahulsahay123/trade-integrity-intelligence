"""Ask the data: conversational analysis with labelled, checked and traceable statements."""
import hmac
import pandas as pd
import streamlit as st
import ui
from tii import assistant, graph, semantic
from tii.config import max_questions, max_new_questions_per_day, access_code
from tii.tools import Session, execute
from views.common import role, names_on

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
AUDIT_COLS = ["timestamp", "role", "persona", "question", "answer", "statements", "evidence", "unverified_numbers",
              "tool_calls", "semantic_model_version", "data_version", "input_tokens", "output_tokens", "seconds"]


def _llm():
    return st.session_state.get("_test_client") or assistant.client()


# ------------------------------------------------------------------ rendering one answer
def _figure(spec, evidence, key):
    r = role()
    if spec["kind"] == "network":
        G = graph.for_role(r)
        sub = graph.neighbourhood(G, spec["focus"], hops=spec.get("hops", 2), max_nodes=80)
        if sub is None or sub.number_of_nodes() < 2:
            return
        st.markdown(f"**{spec['title']}**")
        st.plotly_chart(ui.network_figure(sub, focus=spec["focus"], height=480, use_names=names_on()),
                        width="stretch", key=key)
        st.caption("Shape and colour show the entity type. Dotted lines are proposed links pending expert review.")
        return
    ev = evidence.get(spec["evidence_id"])
    if ev is None or not isinstance(ev.data, pd.DataFrame):
        return
    df, x, y, series = ev.data.copy(), spec["x"], spec["y"], spec.get("series")
    st.markdown(f"**{spec['title']}**")
    if spec["kind"] == "line":
        if not series:
            series, df["_series"] = "_series", ui.nice(y)
        vals = list(dict.fromkeys(df[series].astype(str)))
        df[series] = df[series].astype(str)
        hl = [h for h in (spec.get("highlight") or []) if h in vals] or (vals if len(vals) <= 6 else vals[:1])
        fig = ui.line_chart(df.sort_values(x), x, y, series, percent=bool(spec.get("percent")), height=340, highlight=hl)
        if len(vals) == 1:
            fig.update_layout(showlegend=False)
    else:
        fig = ui.bar_chart(df, x, y, color=series, percent=bool(spec.get("percent")), height=320)
    st.plotly_chart(fig, width="stretch", key=key)
    ui.show_data(df.drop(columns=["_series"], errors="ignore"), key=f"{key}_d")
    st.caption(f"Drawn from evidence {spec['evidence_id']}.")


def _evidence(evidence, key):
    with st.expander(f"Evidence and source records ({len(evidence)} item{'s' if len(evidence) != 1 else ''})"):
        for eid, e in evidence.items():
            st.markdown(f"**{eid} · {e.step}**")
            d = e.detail
            if d.get("row_origin"):
                st.caption("Records used by origin: " + ", ".join(f"{k}: {v:,}" for k, v in d["row_origin"].items()))
            if d.get("note"):
                st.caption(d["note"])
            if d.get("passages"):
                st.dataframe(pd.DataFrame(d["passages"]), hide_index=True, width="stretch")
            elif isinstance(e.data, pd.DataFrame) and not e.data.empty:
                st.dataframe(e.data.head(30), hide_index=True, width="stretch")
            if d.get("sql"):
                st.caption("Query used (built from the governed definitions)")
                st.code(d["sql"], language="sql")
            if d.get("lineage") and st.toggle("Show source records (file and row)", key=f"{key}_{eid}"):
                try:
                    st.dataframe(semantic.source_records(d["lineage"]).head(50), hide_index=True, width="stretch")
                except Exception:
                    st.caption("Source records are not available for this item.")


def _answer(turn, idx, last):
    res = turn["result"]
    with st.chat_message("assistant", avatar=":material/insights:"):
        if res.error:
            st.warning("The assistant could not answer this question just now. Please try again in a moment."
                       if res.error != "offline" else "The assistant is not connected in this environment.")
            return
        st.markdown(res.answer)
        if res.clarifying_question:
            st.info(f"To refine this: {res.clarifying_question}")
        for j, spec in enumerate(res.figures):
            _figure(spec, res.evidence, key=f"fig_{idx}_{j}")
        if res.statements:
            with st.container(border=True):
                st.caption("How each statement is supported")
                for s_ in res.statements:
                    st.markdown(f"{ui.chip(s_['label'])}{s_['text']} &nbsp; "
                                f"<span class='tii-pill'>{', '.join(s_['evidence_ids']) or 'none'}</span> "
                                f"{ui.check_badge(s_['check'])}", unsafe_allow_html=True)
        if res.unmatched_numbers:
            st.markdown(ui.check_badge("Number not found in evidence: " + ", ".join(res.unmatched_numbers))
                        + " <span style='font-size:12.5px'>(in the summary above; treat with care)</span>",
                        unsafe_allow_html=True)
        if res.limitations:
            st.caption(f"Limitations: {res.limitations}")
        if res.evidence:
            _evidence(res.evidence, key=f"ev_{idx}")
        st.caption(("Saved answer, no new analysis needed · " if res.from_cache else "")
                   + f"{len(res.evidence)} evidence item{'s' if len(res.evidence) != 1 else ''} · {res.seconds:.0f}s")
        if last and res.followups:
            st.caption("Suggested next questions")
            for j, (col, q) in enumerate(zip(st.columns(len(res.followups)), res.followups)):
                if col.button(q, key=f"fu_{idx}_{j}", width="stretch"):
                    st.session_state["next_question"] = q
                    st.rerun()


# ------------------------------------------------------------------ offline example (no assistant configured)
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
    return stm


def _offline_example(r):
    with st.chat_message("user", avatar=":material/person:"):
        st.markdown("Where is counterfeit Brand_008 growing, and does enforcement back it up?")
    with st.chat_message("assistant", avatar=":material/insights:"):
        st.markdown("**Kestland (Country_051)** shows the largest rise: counterfeit Regent Blue went from about 5% to 35% of its "
                    "packs between 2028 and 2032, and seizures rose in step. *(Worked example.)*")
        with st.container(border=True):
            st.caption("How each statement is supported")
            for s_ in example(r.key):
                st.markdown(f"{ui.chip(s_['label'])}{s_['text']} &nbsp; <span class='tii-pill'>{', '.join(s_['evidence_ids'])}</span> "
                            f"{ui.check_badge(s_['check'])}", unsafe_allow_html=True)


# ------------------------------------------------------------------ page
def _run(question, r):
    used = st.session_state.get("questions_used", 0)
    chat = st.session_state.setdefault("chat", [])
    s = Session(r, use_names=names_on(), persona=st.session_state.get("persona", "Research analyst"))
    memory = [{"q": t["question"], "a": t["result"].answer} for t in chat if not t["result"].error]
    key = assistant.cache_key(question, s, memory)
    if key not in assistant._ANSWERS:
        if used >= max_questions():
            st.warning(f"This session has reached its limit of {max_questions()} new questions. Saved answers can still be shown.")
            return
        if assistant.daily_used() >= max_new_questions_per_day():
            st.warning("Today's allowance of new questions for this demonstration has been used. Saved answers and all other "
                       "pages remain available.")
            return
    with st.spinner("Analysing the evidence..."):
        res = assistant.ask(question, s, memory, llm=_llm())
    chat.append({"question": question, "result": res, "role": r.key})
    if not res.from_cache and not res.error:
        st.session_state["questions_used"] = used + 1
        assistant.count_new_question()
    if res.audit:
        st.session_state.setdefault("audit", []).append(res.audit)
        graph.write_audit(res.audit)


def _counter(slot):
    used = st.session_state.get("questions_used", 0)
    slot.markdown(f"<div class='tii-kpi'><div class='l'>Questions this session</div><div class='v'>{used} / {max_questions()}</div></div>",
                  unsafe_allow_html=True)


def audit_download(key):
    log = st.session_state.get("audit", [])
    if log:
        csv = pd.DataFrame(log).reindex(columns=AUDIT_COLS).to_csv(index=False).encode("utf-8")
        st.download_button("Download audit log (CSV)", csv, "audit_log.csv", "text/csv", key=key)


def _locked() -> bool:
    return bool(access_code()) and not st.session_state.get("ask_unlocked")


def _access_form():
    with st.form("access", border=True):
        st.markdown("**Enter the access code to ask your own questions**")
        st.caption("The code is shared with invited reviewers. All other pages are open without it.")
        entered = st.text_input("Access code", type="password")
        if st.form_submit_button("Unlock"):
            if hmac.compare_digest(entered.strip().encode(), access_code().encode()):
                st.session_state["ask_unlocked"] = True
                st.rerun()
            st.error("That code is not recognised.")


def render():
    r = role()
    online = _llm() is not None
    locked = online and _locked()
    ready = online and not locked
    ui.page_header("Ask the data", "Ask in plain language; every statement comes back labelled, checked and traceable",
                   "Answers use only governed definitions and the records your role may see.")
    a, b = st.columns([3, 1])
    persona = a.radio("I am a", list(PERSONAS), horizontal=True, key="persona")
    counter = b.empty()
    _counter(counter)

    question = st.session_state.pop("pending_question", None) or st.session_state.pop("next_question", None)
    st.caption("Suggested questions")
    for col, q in zip(st.columns(3), PERSONAS[persona]):
        if col.button(q, key=f"s_{q}", width="stretch", disabled=not ready):
            question = q
    typed = st.chat_input("Ask about markets, brands, Counterfeit Groups, routes, entities or cases", disabled=not ready)
    question = typed or question
    st.markdown("---")

    if not ready:
        if locked:
            if question:                      # keep a question sent from another page until the code is entered
                st.session_state["pending_question"] = question
            _access_form()
            st.caption("Below is a worked example; its checks and evidence are real.")
        else:
            st.info("The assistant is not connected in this environment. Below is a worked example; its checks and evidence are real.")
        _offline_example(r)
        ui.footer()
        return

    if question:
        _run(question.strip(), r)
    _counter(counter)

    chat = st.session_state.get("chat", [])
    if not chat:
        st.caption("Pick a suggested question or type your own below. Follow-up questions remember the conversation.")
    for i, turn in enumerate(chat):
        with st.chat_message("user", avatar=":material/person:"):
            st.markdown(turn["question"])
        _answer(turn, i, last=(i == len(chat) - 1))
    if chat:
        c1, c2, _ = st.columns([1, 1, 3])
        with c1:
            audit_download("dl_ask")
        if c2.button("Start a new conversation", key="clear_chat"):
            st.session_state["chat"] = []
            st.rerun()
    ui.footer()
