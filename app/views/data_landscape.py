import pandas as pd
import streamlit as st
import ui
from tii.config import DOCS_DIR
from tii.model import query


@st.cache_data(show_spinner=False)
def landscape():
    rows = []
    for t, lab in [("event", "Events"), ("sample", "Samples"), ("shipment", "Shipments"), ("party", "Shipment parties"),
                   ("survey_pack", "Survey packs"), ("person", "Persons"), ("cip_entity", "Case entities")]:
        for r in query(f"SELECT record_origin, count(*) n FROM {t} GROUP BY 1").itertuples():
            rows.append({"table": lab, "origin": r.record_origin, "records": int(r.n)})
    dq = query("SELECT * FROM dq_issue")
    return pd.DataFrame(rows), dq, query("SELECT * FROM document_register")


def render():
    lands, dq, docs = landscape()
    client = int(lands[lands.origin == "client extract"].records.sum())
    gen = int(lands[lands.origin != "client extract"].records.sum())
    ui.page_header("Data landscape and quality",
                   "The client extract anchors the analysis; generated data fills the gaps it leaves, and every record says which it is",
                   "Nothing was deleted in cleansing; every fix and flag is logged against its source row.")
    ui.kpis([("Client records", f"{client:,}", "3 anonymized enforcement extracts"),
             ("Generated records", f"{gen:,}", "survey, history, routes, persons, cases"),
             ("Quality rules", "23", "across six quality dimensions"),
             ("Fixed / flagged", f"{(dq.action == 'Fixed automatically').sum()} / {(dq.action == 'Flagged for review').sum()}",
              "automatic fixes / items for review")])
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("##### Survey and history are generated; enforcement records start from the client extract")
        order = ["client extract", "synthetic", "simulated (CIP)"]
        small = lands[lands.table != "Survey packs"]
        fig = ui.bar_chart(small.assign(origin=pd.Categorical(small.origin, order)).sort_values("origin"),
                           "table", "records", color="origin", horizontal=True, colors=ui.ORIGIN, height=340)
        fig.update_layout(barmode="stack", legend=dict(traceorder="normal"))
        fig.update_traces(texttemplate=None)
        st.plotly_chart(fig, width="stretch", key="land")
        ui.source("data model, record counts by origin; survey packs (23,260, all synthetic) not shown to keep the scale readable")
        ui.show_data(lands, "land")
    with c2:
        st.markdown("##### Most issues need a business decision, not a technical fix")
        d = dq.copy()
        rules = d.groupby(["rule_id", "action"]).size().reset_index(name="issues")
        dims = {"DQ01": "Uniqueness", "DQ02": "Conformity", "DQ03": "Conformity", "DQ04": "Conformity", "DQ05": "Conformity",
                "DQ06": "Validity", "DQ07": "Completeness", "DQ08": "Completeness", "DQ09": "Validity", "DQ10": "Consistency",
                "DQ11": "Consistency", "DQ12": "Validity", "DQ13": "Validity", "DQ14": "Validity", "DQ15": "Conformity",
                "DQ16": "Completeness", "DQ17": "Conformity", "DQ18": "Integrity", "DQ19": "Consistency", "DQ20": "Completeness",
                "DQ21": "Validity", "DQ22": "Conformity", "DQ23": "Conformity"}
        rules["dimension"] = rules.rule_id.map(dims)
        by = rules.groupby(["dimension", "action"]).issues.sum().reset_index()
        fig = ui.bar_chart(by, "dimension", "issues", color="action", height=340,
                           colors={"Fixed automatically": ui.CAT[0], "Flagged for review": ui.CAT[1]})
        fig.update_layout(barmode="group")
        st.plotly_chart(fig, width="stretch", key="dq")
        ui.source("data-quality log, 387 entries across the three client extracts")
        ui.show_data(by, "dq")
    st.markdown("##### Four findings that shape every analysis")
    a, b = st.columns(2)
    with a:
        ui.card("Integrity", "The three extracts cannot be joined on event reference",
                "The same reference describes different events in different files (country agrees in 2–4% of cases), so each file's events are kept separate.")
        st.write("")
        ui.card("Validity", "Routing countries are masked to a single value",
                "Routes cannot be read from the extract alone; ordered route legs are generated to fill the gap.")
    with b:
        ui.card("Conformity", "Quantity units are never stated",
                "Two values exceed 500 million. Quantity-based measures carry an assumption until the unit is confirmed.")
        st.write("")
        ui.card("Consistency", "24 non-counterfeit samples carry a Counterfeit Group",
                "This matters because the Counterfeit Group is the existing link between survey and enforcement data.")
    st.markdown("##### Document library")
    st.caption("Synthetic documents from fictional issuers, each linked to the records it describes.")
    show = docs[["doc_id", "doc_type", "event_key", "shipment_id", "cf_group", "case_id", "pages"]].rename(columns={
        "doc_id": "Document", "doc_type": "Type", "event_key": "Event", "shipment_id": "Shipment", "cf_group": "CF Group",
        "case_id": "Case", "pages": "Pages"})
    st.dataframe(show, hide_index=True, width="stretch", key="docs")
    pick = st.selectbox("Open a document", docs.doc_id.tolist(), key="docpick")
    f = docs.set_index("doc_id").file_name[pick]
    st.download_button(f"Download {pick}", (DOCS_DIR / f).read_bytes(), file_name=f, mime="application/pdf")
    ui.footer()
