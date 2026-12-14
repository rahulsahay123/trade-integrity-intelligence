import streamlit as st
import ui

QUESTIONS = [
    ("1", "Where are indicators changing?", "Which markets, products, brands and locations drive material change in illicit-trade indicators?"),
    ("2", "Do the sources agree?", "Where do survey indicators and enforcement or forensic records correspond, diverge, or lack evidence?"),
    ("3", "Who keeps appearing?", "Which organisations, people, locations or equipment recur across records, and what evidence supports each link?"),
    ("4", "What is emerging?", "Which concentrations, sequences, routes or recurring characteristics may signal a new or changing threat?"),
    ("5", "What do we know about a case?", "For a market, product, entity, event or case: what is available, what needs review, and what is missing?"),
]


def render():
    ui.page_header("The challenge", "The data to answer these questions exists, but in separate systems that do not speak to each other",
                   "Analysts spend their time joining sources by hand instead of following the signal.")
    c1, c2, c3 = st.columns(3)
    with c1:
        ui.card("Situation", "Rich but separate sources",
                "Market pack surveys measure illicit share in each market. Enforcement and forensic records hold seizures, "
                "samples and Counterfeit Groups. Case files hold people, companies and leads.")
    with c2:
        ui.card("Complication", "No common thread between them",
                "References differ between systems, key fields are masked or incomplete, and documents hold facts that no "
                "table records. Every cross-source question becomes a manual project.")
    with c3:
        ui.card("Key question", "Can analysts ask, in plain language, and trust the answer?",
                "A governed layer that joins the sources, answers questions conversationally, and shows the evidence "
                "behind every statement.")
    st.markdown("#### Five business questions the solution must answer")
    for n, short, full in QUESTIONS:
        a, b = st.columns([1, 6])
        a.markdown(f"<div class='tii-step' style='min-height:64px;text-align:center'><div class='h' style='font-size:22px'>{n}</div></div>",
                   unsafe_allow_html=True)
        b.markdown(f"<div class='tii-step' style='min-height:64px'><div class='h'>{short}</div><div class='b'>{full}</div></div>",
                   unsafe_allow_html=True)
    st.markdown("#### What good looks like")
    st.markdown("- **Trusted:** governed definitions, data quality made visible, permissions respected.\n"
                "- **Flexible:** any authorised analyst can ask new questions without a new report being built.\n"
                "- **Traceable:** every statement shows whether it is a source fact, a calculation or an interpretation, and where it came from.\n"
                "- **Extensible:** new sources can be added without redesigning what exists.")
    ui.footer()
