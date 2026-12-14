"""Paths and settings. Secrets come from Streamlit secrets, environment variables, or a local
git-ignored .streamlit/secrets.toml, in that order. Nothing secret is stored in the repository."""
from __future__ import annotations
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
CLIENT = DATA / "client_extract" / "cleansed"
SYNTH = DATA / "synthetic" / "structured"
DOCS_DIR = DATA / "synthetic" / "documents"
CONFIG = ROOT / "config"


def _local_secrets() -> dict:
    p = ROOT / ".streamlit" / "secrets.toml"
    if not p.exists():
        return {}
    import tomllib
    return tomllib.loads(p.read_text(encoding="utf-8"))


def secret(name: str, default=None):
    try:
        import streamlit as st
        if name in st.secrets:
            return st.secrets[name]
    except Exception:
        pass
    return os.getenv(name) or _local_secrets().get(name, default)


def claude_model() -> str:
    return secret("CLAUDE_MODEL", "claude-haiku-5-5")


def max_questions() -> int:
    return int(secret("MAX_QUESTIONS_PER_SESSION", 15))


def max_new_questions_per_day() -> int:
    """Backstop across all visitors of a public app. Saved answers are not counted."""
    return int(secret("MAX_NEW_QUESTIONS_PER_DAY", 60))


def access_code() -> str:
    """Optional code that viewers enter before the assistant answers. Empty = no code."""
    return str(secret("ASK_ACCESS_CODE", "") or "")
