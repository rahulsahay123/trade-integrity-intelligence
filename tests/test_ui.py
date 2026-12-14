"""Every page renders without errors, and no technology or vendor name appears in any visible text."""
import re
import sys
from pathlib import Path
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "app" / "streamlit_app.py")
TECH = re.compile(r"\b(claude|anthropic|haiku|sonnet|opus|neo4j|aura|duckdb|streamlit|snowflake|cypher|networkx|plotly|"
                  r"python|pandas|openai|gpt|llm|vector|sql server)\b", re.I)
PAGES = ["Executive summary", "challenge", "data", "findings", "ask", "connections", "governance"]
_OLD = ["views/executive.py",
         "views/connections.py", "views/governance.py"]


def visible_text(at):
    parts = []
    for kind in ("markdown", "caption", "title", "header", "subheader", "info", "warning", "error", "button", "text",
                 "selectbox", "radio", "toggle", "expander", "tabs"):
        for el in getattr(at, kind, []):
            for attr in ("value", "label", "body", "proto"):
                v = getattr(el, attr, None)
                if isinstance(v, str):
                    parts.append(v)
    return "\n".join(parts)


VIEWS = ["executive", "challenge", "data_landscape", "findings", "ask", "connections", "governance"]
SCRIPT = """
import sys
sys.path.insert(0, {app!r})
import ui
import streamlit as st
st.session_state.setdefault("_pages", {{"ask": None}})
from views import {view}
{view}.render()
"""


def test_every_page_renders_and_names_no_technology():
    for view in VIEWS:
        at = AppTest.from_string(SCRIPT.format(app=str(ROOT / "app"), view=view), default_timeout=180).run()
        assert not at.exception, (view, [e.value for e in at.exception])
        text = re.sub(r"<[^>]+>", " ", visible_text(at))
        assert len(text) > 200, view
        found = sorted({m.group(0).lower() for m in TECH.finditer(text)})
        assert not found, (view, found)
