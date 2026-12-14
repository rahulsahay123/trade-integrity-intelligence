import pandas as pd
import streamlit as st
import ui
from tii.security import ROLES

STEPS = [("1. Client extracts", "Anonymized enforcement records enter as received; names are neutralized first."),
         ("2. Quality rules", "23 rules fix what is unambiguous and flag the rest, logged against the source row."),
         ("3. Governed data layer", "One model of events, samples, shipments, surveys and cases, with origin on every record."),
         ("4. Business definitions", "Metrics are defined once; placeholders are flagged until the data owner confirms them."),
         ("5. Knowledge graph", "Entities and links across records, documents and cases; proposed links await review."),
         ("6. AI assistant", "Answers in plain language using only the governed tools; cites evidence for every statement.")]


def render():
    ui.page_header("How it works and governance", "Every answer can be traced from the statement back to the source row or document page",
                   "Controls are built into the flow, not added at the end.")
    for col, (h, b) in zip(st.columns(6), STEPS):
        col.markdown(f"<div class='tii-step'><div class='h'>{h}</div><div class='b'>{b}</div></div>", unsafe_allow_html=True)
    st.markdown("#### How a statement is labelled and checked")
    lab = pd.DataFrame([
        ("Source fact", "Read directly from a record or document", "Must cite evidence"),
        ("Calculated result", "Produced by a governed metric or analysis", "Must cite evidence; numbers are checked against it"),
        ("AI interpretation", "The assistant's reading, or a proposed link", "Shown for review; never treated as a finding"),
        ("Assumption", "A stated premise, e.g. a placeholder definition", "Listed with the answer")], columns=["Label", "Meaning", "Control"])
    for r in lab.itertuples():
        st.markdown(f"{ui.chip(r.Label)} {r.Meaning}. <span style='color:{ui.U['ink_secondary']}'>{r.Control}.</span>", unsafe_allow_html=True)
    st.markdown("Every number in a statement is compared with the evidence it cites: "
                + ui.check_badge("Verified") + " &nbsp; " + ui.check_badge("Number not found in evidence") + " &nbsp; "
                + ui.check_badge("No evidence cited"), unsafe_allow_html=True)
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### Access by role")
        st.dataframe(pd.DataFrame([{"Role": r.name, "Markets": ", ".join(r.markets) or "All",
                                    "Case records": "Yes" if r.case_platform else "No", "Applies to": "data, charts, graph and assistant"}
                                   for r in ROLES.values()]), hide_index=True, width="stretch")
        st.caption("Access is applied before data reaches any analysis, so restricted records never reach the assistant.")
    with c2:
        st.markdown("#### Audit log")
        log = pd.DataFrame(st.session_state.get("audit", []), columns=["timestamp", "role", "question", "unverified_numbers"]).rename(
            columns={"timestamp": "Time", "role": "Role", "question": "Question", "unverified_numbers": "Unverified numbers"})
        st.dataframe(log, hide_index=True, width="stretch")
        st.caption("Each question is logged with role, answer, statement checks, evidence and data versions. Entries are kept "
                   "permanently and can be downloaded.")
        from views.ask import audit_download
        audit_download("dl_gov")
    st.markdown("#### Capability status")
    st.dataframe(pd.DataFrame([
        ("Plain-language questions with follow-ups and memory", "Prototype"),
        ("Governed metric definitions", "Configured; definitions to confirm with the data owner"),
        ("Survey versus enforcement verdicts", "Configured; thresholds to tune"),
        ("Data quality rules and issue log", "Configured"),
        ("Knowledge graph and entity matching", "Prototype"),
        ("Links extracted from documents", "Prototype; pending expert review"),
        ("Role-based access", "Simulated"),
        ("Case records", "Simulated"),
        ("Survey data and extended history", "Synthetic"),
        ("Enforcement records", "Client extract, cleansed")], columns=["Capability", "Status"]), hide_index=True, width="stretch")
    ui.footer()
