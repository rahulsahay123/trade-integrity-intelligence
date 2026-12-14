"""A scripted stand-in for the language model, for tests and local previews without an API key.
It replays fixed tool calls; the tools, evidence, checks and charts it triggers are all real."""
from types import SimpleNamespace as NS

SCRIPTS = {
    "stringified": [
        [("find_changes", {"metric": "survey_counterfeit_share", "by": "market", "filters": {"brand": "Brand_008"}})],
        [("respond", {"answer_markdown": "**Kestland (Country_051)** rose most.",
                      "statements": '[{"text": "Brand_008 share in Country_051 rose 30.0 points.", '
                                    '"label": "Calculated result", "evidence_ids": "E1"}]',
                      "followups": '["Which Counterfeit Group is behind it?", "How does it reach Country_051?"]'})],
    ],
    "cutoff": [
        [("find_changes", {"metric": "survey_counterfeit_share", "by": "market", "filters": {"brand": "Brand_008"}})],
        [("respond", {"answer_markdown": "**Kestland (Country_051)** rose most."})],      # truncated: no statements
        [("respond", {"answer_markdown": "**Kestland (Country_051)** rose most.",
                      "statements": [{"text": "Brand_008 share in Country_051 rose 30.0 points.", "label": "Calculated result",
                                      "evidence_ids": ["E1"]}], "followups": ["a", "b", "c"]})],
    ],
    "plain": [
        [("find_changes", {"metric": "survey_counterfeit_share", "by": "market", "filters": {"brand": "Brand_008"}})],
        "TEXT",
        [("respond", {"answer_markdown": "**Kestland (Country_051)** rose most.",
                      "statements": [{"text": "Brand_008 share in Country_051 rose 30.0 points.", "label": "Calculated result",
                                      "evidence_ids": ["E1"]}], "followups": ["a", "b", "c"]})],
    ],
    "brand_008": [
        [("find_changes", {"metric": "survey_counterfeit_share", "by": "market", "filters": {"brand": "Brand_008"}}),
         ("query_metrics", {"metrics": ["survey_counterfeit_share"], "dimensions": ["half_year"],
                            "filters": {"market": "Country_051", "brand": "Brand_008"}})],
        [("compare_sources", {"market": "Country_051", "brand": "Brand_008"}),
         ("make_chart", {"evidence_id": "E2", "kind": "line", "x": "half_year", "y": "survey_counterfeit_share",
                         "percent": True, "title": "Counterfeit share of Regent Blue packs in Kestland"})],
        [("respond", {
            "answer_markdown": "**Kestland (Country_051)** has the largest rise: counterfeit Regent Blue (Brand_008) went from "
                               "4.6% of surveyed packs in 2028-H1 to 34.6% in 2032-H2. Enforcement records rise in step, so "
                               "the two sources tell the same story.",
            "statements": [
                {"text": "Counterfeit share of Brand_008 in Country_051 rose from 4.6% to 34.6%, up 30.0 percentage points.",
                 "label": "Calculated result", "evidence_ids": ["E1"]},
                {"text": "Events with counterfeit samples rose from 2.0 per period early on to 12.0 late.",
                 "label": "Calculated result", "evidence_ids": ["E3"]},
                {"text": "Survey and enforcement correspond: both are rising.", "label": "Calculated result", "evidence_ids": ["E3"]},
                {"text": "The parallel rise suggests a sustained supply route rather than a one-off consignment.",
                 "label": "AI interpretation", "evidence_ids": ["E1", "E3"]}],
            "limitations": "Survey data is synthetic; the comparison thresholds are placeholders to agree with the data owner.",
            "followups": ["Which Counterfeit Group is behind it?", "How does it reach Country_051?",
                          "Which organisations carry it?"]})],
    ],
    "kaspar": [
        [("find_connection", {"a": "Kaspar Venn", "b": "Selmar Distribution"}),
         ("show_network", {"focus": "Kaspar Venn", "hops": 2, "title": "Network around Kaspar Venn"})],
        [("respond", {
            "answer_markdown": "Kaspar Venn is linked to Selmar Distribution only **through documents and case records**, "
                               "not through enforcement data. The path runs via seizure report DOC-SR-00213 and Tallow Bay "
                               "Traders, and every hop is pending expert review.",
            "statements": [
                {"text": "Kaspar Venn is named as the onward-leg driver in seizure report DOC-SR-00213, page 2.",
                 "label": "Source fact", "evidence_ids": ["E1"]},
                {"text": "The same report names Tallow Bay Traders as road consignee.", "label": "Source fact", "evidence_ids": ["E1"]},
                {"text": "The case-record link from Tallow Bay Traders to Selmar Distribution has no supporting evidence.",
                 "label": "Calculated result", "evidence_ids": ["E1"]},
                {"text": "Treat this as a lead for review, not an established connection.", "label": "AI interpretation",
                 "evidence_ids": ["E1"]}],
            "limitations": "Links extracted from documents are proposals pending expert review.",
            "followups": ["Give me a case brief for Tallow Bay Traders.", "Which seizures mention Nordline Logistics?",
                          "What evidence is missing for this link?"]})],
    ],
    "default": [
        [("recurring_entities", {"kind": "Organization", "min_events": 5})],
        [("respond", {
            "answer_markdown": "**Nordline Logistics Ltd (Organization_023)** recurs most, in 46 events across six markets, and "
                               "is a proposed match to case record CIP-E-001.",
            "statements": [
                {"text": "Organization_023 appears in 46 events between 2028 and 2032.", "label": "Source fact", "evidence_ids": ["E1"]},
                {"text": "Organization_080 appears in 38 events.", "label": "Source fact", "evidence_ids": ["E1"]},
                {"text": "The match to CIP-E-001 is proposed and pending review.", "label": "Calculated result", "evidence_ids": ["E1"]}],
            "followups": ["How is Kaspar Venn connected to Selmar Distribution?", "Show the network around Organization_023.",
                          "Which routes does Organization_023 carry?"]})],
    ],
}


def pick(question: str) -> str:
    q = question.lower()
    if "plain text" in q:
        return "plain"
    if "cut off" in q:
        return "cutoff"
    if "as text" in q:
        return "stringified"
    if "kaspar" in q:
        return "kaspar"
    if "brand_008" in q or "country_051" in q or "changing most" in q:
        return "brand_008"
    return "default"


class FakeLLM:
    def __init__(self):
        self.calls = 0
        self.messages = self

    def create(self, **kw):
        self.calls += 1
        first = kw["messages"][0]["content"]
        question = first.split("Question: ")[-1]
        script = SCRIPTS[pick(question)]
        rnd = sum(1 for m in kw["messages"] if m["role"] == "assistant")
        step = script[min(rnd, len(script) - 1)]
        blocks = [NS(type="thinking", thinking="Planning which tools to use.", signature="sig")]   # real replies start like this
        if step == "TEXT":
            return NS(content=blocks + [NS(type="text", text="Kestland rose most.")], stop_reason="end_turn",
                      usage=NS(input_tokens=1000, output_tokens=50, cache_read_input_tokens=0, cache_creation_input_tokens=0))
        blocks += [NS(type="tool_use", id=f"tu_{rnd}_{i}", name=n, input=a) for i, (n, a) in enumerate(step)]
        assert "tool_choice" not in kw or kw["tool_choice"]["type"] == "auto", "forced tool use is not allowed with thinking"
        return NS(content=blocks, stop_reason="tool_use",
                  usage=NS(input_tokens=1200, output_tokens=180, cache_read_input_tokens=5200, cache_creation_input_tokens=0))
