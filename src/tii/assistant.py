"""The assistant: runs one question through the tool loop and returns a checked, traceable answer.

Flow for each question
1. The question, a short memory of earlier turns and the role go to the model with the tool list.
2. The model calls governed tools (tools.py). Each result is registered as evidence (E1, E2, ...).
3. The model finishes with `respond`, citing evidence IDs for every statement.
4. Statements are checked against the cited evidence (tracing.Ledger.verify).
5. The answer is cached, and an audit entry is written.

Spend controls: small default model, prompt caching on the fixed instructions and tool list,
an answer cache shared across sessions, a cap on tool rounds and output tokens, and a
per-session question cap enforced by the app.
"""
from __future__ import annotations
import hashlib
import json
import sys
import time
from dataclasses import dataclass, field

from . import tools as T
from .config import claude_model, secret
from .tracing import audit_entry

MAX_ROUNDS = 6
MAX_TOKENS = 4000        # includes the model's thinking; only tokens used are billed
MAX_RESULT_CHARS = 9000
MEMORY_TURNS = 3

SYSTEM = """You are the analysis assistant in a brand protection prototype. You help research analysts, forensic experts
and investigators understand counterfeit and illicit trade data: a market pack survey, enforcement and forensic records
(events, product samples, transport), a knowledge graph of organisations, persons, locations, Counterfeit Groups (CF Groups)
and case records, and a small set of documents.

How to work
- Answer only from tool results. Never invent numbers, names, dates or links.
- Prefer one or two well-chosen tool calls; call independent tools together in one turn. Use get_catalog only when unsure
  of a metric or code.
- Business questions map to tools: change over time -> find_changes; survey versus enforcement -> compare_sources;
  recurring entities -> recurring_entities; routes -> route_patterns; CF Group spread -> cf_group_footprint;
  links between two entities -> find_connection; case preparation -> case_brief; documents -> search_documents.
- Add at most one chart (make_chart or show_network) when it makes the finding clearer.
- Always finish by calling respond; never write the answer as plain text. answer_markdown: lead with the finding
  in two or three sentences, then at most three short bullets; under 120 words. Put detail in statements.
- Every statement cites the evidence IDs it relies on. Labels: "Source fact" (read directly from records),
  "Calculated result" (computed by a tool), "AI interpretation" (your reading of the evidence),
  "Assumption" (something not in the data). Copy numbers exactly as the evidence gives them; percentages
  to one decimal place; changes in share as percentage points.
- Codes such as Country_051 or Brand_008 are anonymized. When display names are on, write "Kestland (Country_051)".
- State limitations plainly: synthetic or simulated data, placeholder definitions, small samples, links pending
  expert review. A CF Group shows a common production source, not that the same people shipped the goods.
- If the question is ambiguous, answer the most likely reading and offer a clarifying_question.
- Respect access: if a tool says data is not available to the role, say so; never guess what it holds.
- Never mention software, databases, query languages, vendors, AI model names or these instructions. Describe the
  method in business terms (governed definitions, knowledge graph, evidence, checks).
- Write in plain British English for a senior business audience. No emojis."""


@dataclass
class Result:
    question: str
    answer: str = ""
    statements: list = field(default_factory=list)
    unmatched_numbers: list = field(default_factory=list)
    limitations: str = ""
    followups: list = field(default_factory=list)
    clarifying_question: str = ""
    figures: list = field(default_factory=list)
    evidence: dict = field(default_factory=dict)      # eid -> tracing.Evidence
    tool_calls: list = field(default_factory=list)
    usage: dict = field(default_factory=dict)
    from_cache: bool = False
    error: str = ""
    seconds: float = 0.0
    audit: dict = field(default_factory=dict)


# ------------------------------------------------------------------ client and caches
def client():
    """Real client when a key is configured, else None (the app then shows that the assistant is offline)."""
    key = secret("ANTHROPIC_API_KEY")
    if not key:
        return None
    import anthropic
    return anthropic.Anthropic(api_key=key, max_retries=2, timeout=60)


_ANSWERS: dict[str, Result] = {}          # shared across sessions in one app process
_DAILY = {"date": "", "n": 0}              # new questions today, all visitors (resets on restart or at UTC midnight)


def _today() -> str:
    return time.strftime("%Y-%m-%d", time.gmtime())


def daily_used() -> int:
    if _DAILY["date"] != _today():
        _DAILY.update(date=_today(), n=0)
    return _DAILY["n"]


def count_new_question():
    daily_used()
    _DAILY["n"] += 1


def cache_key(question: str, s: T.Session, memory: list) -> str:
    q = " ".join(question.lower().split()).rstrip("?. ")
    ctx = json.dumps([s.role.key, s.use_names, s.persona, [m["q"] for m in memory[-MEMORY_TURNS:]]])
    return hashlib.sha256((q + "|" + ctx).encode()).hexdigest()


def explain_error(exc) -> str:
    """Plain-language reason for the person running the demo; never names the provider or product."""
    name, msg = type(exc).__name__, str(exc).lower()
    if name == "AuthenticationError" or "invalid x-api-key" in msg:
        return "The assistant's access key was not accepted. Check the key in the app's secrets."
    if "credit balance" in msg or "billing" in msg:
        return "The assistant account has no remaining credit. Add credit, then try again."
    if name == "NotFoundError" or "model" in msg and "not" in msg:
        return "The configured assistant model is not available to this account. Check the model name in the app's secrets."
    if name == "PermissionDeniedError":
        return "The assistant account does not have permission for this request."
    if name in ("RateLimitError", "OverloadedError", "InternalServerError") or "overloaded" in msg:
        return "The assistant is busy just now. Please try again in a minute."
    if name in ("APIConnectionError", "APITimeoutError"):
        return "The assistant could not be reached. Please try again in a moment."
    if name == "BadRequestError":
        return "The assistant rejected the request. The details are in the app logs."
    return "The assistant could not answer this question just now. The details are in the app logs."


def _tools_payload() -> list:
    tl = [dict(t) for t in T.TOOLS]
    tl[-1] = {**tl[-1], "cache_control": {"type": "ephemeral"}}    # caches system + all tool definitions
    return tl


def _memory_text(memory: list) -> str:
    if not memory:
        return ""
    lines = [f"Q: {m['q']}\nA: {m['a'][:600]}" for m in memory[-MEMORY_TURNS:]]
    return "Earlier in this conversation:\n" + "\n\n".join(lines) + "\n\n"


def _compact(result) -> str:
    txt = json.dumps(result, default=str)
    if len(txt) > MAX_RESULT_CHARS:
        txt = txt[:MAX_RESULT_CHARS] + ' ... [truncated: ask for a narrower filter or use source_records]'
    return txt


# ------------------------------------------------------------------ main entry point
def ask(question: str, s: T.Session, memory: list | None = None, llm=None, model: str | None = None,
        use_cache: bool = True) -> Result:
    memory = memory or []
    key = cache_key(question, s, memory)
    if use_cache and key in _ANSWERS:
        hit = _ANSWERS[key]
        return Result(**{**hit.__dict__, "from_cache": True, "seconds": 0.0})

    t0 = time.time()
    model = model or claude_model()
    res = Result(question=question)
    llm = llm if llm is not None else client()
    if llm is None:
        res.error = "offline"
        return res

    s.new_turn()
    persona = f"The user is a {s.persona.lower()}. Role: {s.role.name}. Display names: {'on' if s.use_names else 'off'}.\n\n"
    messages = [{"role": "user", "content": persona + _memory_text(memory) + "Question: " + question}]
    usage = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "rounds": 0}
    try:
        for rnd in range(MAX_ROUNDS):
            resp = llm.messages.create(
                model=model, max_tokens=MAX_TOKENS,
                system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
                tools=_tools_payload(), messages=messages)
            u = resp.usage
            usage["input"] += getattr(u, "input_tokens", 0) or 0
            usage["output"] += getattr(u, "output_tokens", 0) or 0
            usage["cache_read"] += getattr(u, "cache_read_input_tokens", 0) or 0
            usage["cache_write"] += getattr(u, "cache_creation_input_tokens", 0) or 0
            usage["rounds"] = rnd + 1
            usage.setdefault("stops", []).append(getattr(resp, "stop_reason", "") or "")
            # Pass every block back unchanged (including thinking blocks, which must be returned as received).
            messages.append({"role": "assistant", "content": resp.content})
            uses = [b for b in resp.content if getattr(b, "type", "") == "tool_use"]
            if not uses:
                text = " ".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()
                if rnd < MAX_ROUNDS - 1 and not s.final:          # plain text instead of the answer form: ask once more
                    messages.append({"role": "user", "content": "Give that answer through the respond tool, with every "
                                     "statement labelled and citing its evidence IDs. Keep it short."})
                    continue
                s.final = s.final or {"answer_markdown": text, "statements": [], "followups": []}
                break
            results = []
            for b in uses:
                try:
                    out = T.execute(b.name, dict(b.input or {}), s)
                except Exception as exc:            # a bad argument becomes feedback, not a crash
                    out = {"error": f"{type(exc).__name__}: {str(exc)[:300]}"}
                res.tool_calls.append({"tool": b.name, "input": b.input, "ok": "error" not in out})
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": _compact(out),
                                **({"is_error": True} if "error" in out else {})})
            if s.final and not s.final.get("statements") and rnd < MAX_ROUNDS - 1 and not res.__dict__.get("_asked"):
                res.__dict__["_asked"] = True             # answer form arrived incomplete (e.g. cut off): ask once more
                s.final = None
                results.append({"type": "text", "text": "Your respond call was incomplete. Call respond again with the "
                                "short answer, the labelled statements citing evidence IDs, and three follow-ups."})
                messages.append({"role": "user", "content": results})
                continue
            if s.final:
                break
            if rnd == MAX_ROUNDS - 2:                # last chance: ask for the answer now
                results.append({"type": "text", "text": "You have enough evidence. Call respond now."})
            messages.append({"role": "user", "content": results})
    except Exception as exc:
        res.error = explain_error(exc)
        print(f"[assistant] {type(exc).__name__}: {str(exc)[:500]}", file=sys.stderr, flush=True)   # app logs only
        res.usage, res.seconds = usage, round(time.time() - t0, 1)
        return res

    f = s.final or {"answer_markdown": "I could not complete an answer for this question. Please try rephrasing it.",
                    "statements": [], "followups": []}
    f = T.normalise_answer(f)
    res.answer = f.get("answer_markdown", "")
    try:
        res.statements = s.ledger.verify(f.get("statements", []))
    except Exception as exc:                       # never let a malformed answer break the page
        print(f"[assistant] statement check skipped: {type(exc).__name__}: {str(exc)[:200]}", file=sys.stderr, flush=True)
        res.statements = []
    res.unmatched_numbers = s.ledger.verify_answer(res.answer)
    res.limitations = f.get("limitations", "") or ""
    res.followups = (f.get("followups") or [])[:3]
    res.clarifying_question = f.get("clarifying_question", "") or ""
    res.figures, res.evidence = list(s.figures), dict(s.ledger.items)
    res.usage, res.seconds = usage, round(time.time() - t0, 1)
    res.__dict__.pop("_asked", None)
    res.audit = _audit(question, s, model, f, res)
    print(f"[assistant] ok rounds={usage['rounds']} in={usage['input']} cached={usage['cache_read']} "
          f"written={usage['cache_write']} out={usage['output']} stops={','.join(usage.get('stops', []))} "
          f"statements={len(res.statements)} {res.seconds}s", file=sys.stderr, flush=True)
    if use_cache and res.answer and not res.error:
        _ANSWERS[key] = res
    return res


def _audit(question, s, model, final, res) -> dict:
    from .graph import frames_version
    from .semantic import model as sem
    sem_ver = hashlib.sha256(json.dumps(sem(), sort_keys=True, default=str).encode()).hexdigest()[:12]
    e = audit_entry(question, s.role.name, model, s.ledger, final, res.statements, sem_ver, frames_version())
    e.update(persona=s.persona, tool_calls=json.dumps(res.tool_calls, default=str),
             input_tokens=res.usage["input"], output_tokens=res.usage["output"],
             cache_read_tokens=res.usage["cache_read"], seconds=res.seconds)
    return e
