"""Trade Integrity Intelligence: entry point and navigation."""
import ui  # noqa: F401  (sets path, theme, chart template)
import streamlit as st
from tii.security import ROLES
from views import executive, challenge, data_landscape, findings, ask, connections, governance

st.set_page_config(page_title="Trade Integrity Intelligence", layout="wide", initial_sidebar_state="expanded")

pages = {
    "exec": st.Page(executive.render, title="Executive summary", url_path="summary", default=True),
    "challenge": st.Page(challenge.render, title="The challenge", url_path="challenge"),
    "data": st.Page(data_landscape.render, title="Data landscape and quality", url_path="data"),
    "findings": st.Page(findings.render, title="Findings", url_path="findings"),
    "ask": st.Page(ask.render, title="Ask the data", url_path="ask"),
    "connections": st.Page(connections.render, title="Connections", url_path="connections"),
    "governance": st.Page(governance.render, title="How it works and governance", url_path="governance"),
}
st.session_state["_pages"] = pages
nav = st.navigation({"Story": [pages[k] for k in ("exec", "challenge", "data", "findings")],
                     "Explore": [pages["ask"], pages["connections"]],
                     "Method": [pages["governance"]]})

with st.sidebar:
    st.markdown("**Trade Integrity Intelligence**")
    st.caption("Brand protection analytics · prototype")
    st.selectbox("Viewing as", list(ROLES), key="role_key", format_func=lambda k: ROLES[k].name,
                 help="Access is applied before any data reaches the analysis or the assistant.")
    st.caption(ROLES[st.session_state.get("role_key", "global")].description)
    st.toggle("Show display names", value=True, key="use_names",
              help="Fictional names beside the anonymized codes, for readability.")
nav.run()
