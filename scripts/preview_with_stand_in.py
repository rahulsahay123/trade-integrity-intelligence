"""Local preview only: runs the app with the scripted stand-in instead of the live model.
Usage: streamlit run scripts/preview_with_stand_in.py"""
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "tests")]
import streamlit as st  # noqa: E402
from fake_llm import FakeLLM  # noqa: E402

st.session_state.setdefault("_test_client", FakeLLM())
runpy.run_path(str(ROOT / "app" / "streamlit_app.py"), run_name="__main__")
