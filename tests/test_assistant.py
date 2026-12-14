"""The assistant loop, run against the scripted stand-in: real tools, evidence, checks, charts, cache and audit."""
import re
import sys
from pathlib import Path
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
from fake_llm import FakeLLM  # noqa: E402
from test_ui import TECH, visible_text  # noqa: E402
from tii import assistant  # noqa: E402
from tii.security import ROLES  # noqa: E402
from tii.tools import Session  # noqa: E402


def test_loop_verifies_statements_and_draws_chart():
    llm = FakeLLM()
    r = assistant.ask("Where is Brand_008 growing?", Session(ROLES["global"]), llm=llm, use_cache=False)
    assert not r.error and r.answer.startswith("**Kestland")
    assert [s["check"] for s in r.statements][:3] == ["Verified", "Verified", "Evidence cited"]
    assert r.unmatched_numbers == []
    assert r.figures and r.figures[0]["kind"] == "line"
    assert set(r.evidence) == {"E1", "E2", "E3"}
    assert r.audit["question"] == "Where is Brand_008 growing?" and r.audit["data_version"]
    assert llm.calls == 3


def test_wrong_number_is_flagged():
    r = assistant.ask("Which organisations recur?", Session(ROLES["global"]), llm=FakeLLM(), use_cache=False)
    checks = {s["text"]: s["check"] for s in r.statements}
    assert checks["Organization_023 appears in 46 events between 2028 and 2032."] == "Verified"
    assert checks["Organization_080 appears in 38 events."].startswith("Number not found")


def test_answer_cache_avoids_second_call():
    llm = FakeLLM()
    s = Session(ROLES["global"])
    first = assistant.ask("How is Kaspar Venn connected to Selmar Distribution?", s, llm=llm)
    n = llm.calls
    again = assistant.ask("how is kaspar venn connected to selmar distribution", Session(ROLES["global"]), llm=llm)
    assert again.from_cache and llm.calls == n and again.answer == first.answer
    other_role = assistant.ask("How is Kaspar Venn connected to Selmar Distribution?", Session(ROLES["market"]), llm=llm)
    assert not other_role.from_cache            # cache is per role


def test_offline_without_key(monkeypatch):
    monkeypatch.setattr(assistant, "client", lambda: None)
    r = assistant.ask("anything new", Session(ROLES["global"]), use_cache=False)
    assert r.error == "offline"


def test_prompt_never_names_technology_to_users():
    for tool in __import__("tii.tools", fromlist=["TOOLS"]).TOOLS:
        assert not TECH.search(tool["description"]), tool["name"]


SCRIPT = """
import sys
sys.path[:0] = [{app!r}, {tests!r}]
import ui
import streamlit as st
from fake_llm import FakeLLM
st.session_state.setdefault("_pages", {{"ask": None}})
st.session_state.setdefault("_test_client", FakeLLM())
from views import ask
ask.render()
"""


def test_chat_page_end_to_end_and_cap():
    at = AppTest.from_string(SCRIPT.format(app=str(ROOT / "app"), tests=str(ROOT / "tests")), default_timeout=180).run()
    assert not at.exception
    at.chat_input[0].set_value("Where is Brand_008 growing in Country_051?").run()
    assert not at.exception, [e.value for e in at.exception]
    text = re.sub(r"<[^>]+>", " ", visible_text(at))
    assert "Kestland" in text and "Verified" in text
    assert not TECH.search(text.replace("Query used", ""))
    assert at.session_state["questions_used"] == 1 and len(at.session_state["audit"]) == 1
    at.session_state["questions_used"] = 15
    at.chat_input[0].set_value("Which organisations recur across seizures?").run()
    assert any("limit" in w.value for w in at.warning)


def _page(env: str):
    return AppTest.from_string(f"import os\n{env}\n" + SCRIPT.format(app=str(ROOT / "app"), tests=str(ROOT / "tests")),
                               default_timeout=180)


def test_access_code_locks_and_unlocks(monkeypatch):
    monkeypatch.setenv("ASK_ACCESS_CODE", "review-2026")
    at = _page("").run()
    assert not at.exception and at.chat_input[0].disabled
    at.text_input[0].set_value("wrong")
    at.button(key="FormSubmitter:access-Unlock").click().run()
    assert any("not recognised" in e.value for e in at.error)
    at.text_input[0].set_value("review-2026")
    at.button(key="FormSubmitter:access-Unlock").click().run()
    assert at.session_state["ask_unlocked"] and not at.chat_input[0].disabled


def test_daily_limit_blocks_new_but_not_saved_questions(monkeypatch):
    monkeypatch.setattr(assistant, "_DAILY", {"date": assistant._today(), "n": 0})
    monkeypatch.setenv("MAX_NEW_QUESTIONS_PER_DAY", "1")
    at = _page("").run()
    at.chat_input[0].set_value("Where is Brand_008 growing in Country_051 today?").run()
    assert at.session_state["questions_used"] == 1
    at.chat_input[0].set_value("A brand new question about routes").run()
    assert any("allowance" in w.value for w in at.warning)


def test_errors_are_explained_without_naming_technology():
    class AuthenticationError(Exception): ...
    class BadRequestError(Exception): ...
    class Boom:
        def __init__(self, exc): self.exc, self.messages = exc, self
        def create(self, **kw): raise self.exc
    r = assistant.ask("q1 unique", Session(ROLES["global"]), llm=Boom(AuthenticationError("invalid x-api-key")), use_cache=False)
    assert "access key" in r.error and not TECH.search(r.error)
    r = assistant.ask("q2 unique", Session(ROLES["global"]), llm=Boom(BadRequestError("Your credit balance is too low")), use_cache=False)
    assert "credit" in r.error and not TECH.search(r.error)


def test_plain_text_answer_is_sent_back_for_the_answer_form():
    llm = FakeLLM()
    r = assistant.ask("plain text first please", Session(ROLES["global"]), llm=llm, use_cache=False)
    assert r.statements and r.statements[0]["check"] == "Verified"     # "30.0 points" now read as percentage points
    assert llm.calls == 3 and r.followups


def test_incomplete_answer_form_is_requested_again():
    llm = FakeLLM()
    r = assistant.ask("answer gets cut off", Session(ROLES["global"]), llm=llm, use_cache=False)
    assert r.statements and r.followups and llm.calls == 3


def test_statements_sent_as_text_are_accepted():
    r = assistant.ask("statements sent as text", Session(ROLES["global"]), llm=FakeLLM(), use_cache=False)
    assert r.statements[0]["check"] == "Verified" and r.statements[0]["evidence_ids"] == ["E1"]
    assert len(r.followups) == 2
