"""Shared state helpers for all pages."""
import streamlit as st
from tii.security import ROLES
from tii.model import label


def role():
    return ROLES[st.session_state.get("role_key", "global")]


def names_on() -> bool:
    return st.session_state.get("use_names", True)


def L(code) -> str:
    return label(code, names_on())


def ask(question: str):
    """Queue a question for the assistant page and switch to it."""
    st.session_state["pending_question"] = question
    st.switch_page(st.session_state["_pages"]["ask"])
