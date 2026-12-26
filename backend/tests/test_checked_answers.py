"""A streamed answer that scores poorly against its sources is revised, and flagged if it is still weak."""
from types import SimpleNamespace

import pytest

import config
from agents.memory import MemoryAgent
from graph.workflow import MultiAgentSystem

LONG_ANSWER = "The report says things that its sources do not really support. " * 6


class Verifier:
    def __init__(self, scores):
        self.scores, self.calls = list(scores), []

    def verify(self, answer, context, sources, force_llm_check=False):
        self.calls.append((answer, force_llm_check))
        return {"confidence": self.scores.pop(0), "citations": sources, "flags": [], "unsupported_claims": None}


class Reflector:
    def __init__(self, revised="A tighter answer that sticks to the sources."):
        self.revised, self.calls = revised, 0

    def reflect(self, question, answer, context):
        self.calls += 1
        return {"answer": self.revised, "changed": self.revised != answer, "notes": ""}


def system(scores, reflector=None):
    s = MultiAgentSystem.__new__(MultiAgentSystem)
    s.verifier, s.reflector = Verifier(scores), reflector or Reflector()
    s.memory = MemoryAgent()
    stored = {}
    s.cache_manager = SimpleNamespace(set_response=lambda k, v: stored.update({k: v}))
    s._response_key = lambda *a: "key"
    s.stored = stored
    return s


def finalize(s, answer=LONG_ANSWER, route="local", memory=None):
    return s.finalize("what does it say?", answer, route, ["a.pdf"], context="some context", memory=memory or s.memory)


def test_a_poorly_scoring_answer_is_rewritten_and_scored_again():
    s = system([0.2, 0.7])
    result = finalize(s)
    assert result["answer"] == "A tighter answer that sticks to the sources." and result["revised"] is True
    assert result["confidence"] == 0.7
    assert s.reflector.calls == 1 and [a for a, _ in s.verifier.calls][1] == result["answer"]


def test_the_revised_answer_is_what_the_conversation_and_cache_remember():
    s = system([0.2, 0.7])
    memory = MemoryAgent()
    result = finalize(s, memory=memory)
    assert memory.get_history()[-1][1] == result["answer"]
    assert s.stored["key"]["answer"] == result["answer"]


def test_a_well_scoring_answer_is_left_alone():
    s = system([0.9])
    result = finalize(s)
    assert result["answer"] == LONG_ANSWER and result["revised"] is False and s.reflector.calls == 0


def test_a_very_low_score_after_revision_gets_a_closer_llm_check():
    s = system([0.1, 0.2, 0.2])
    finalize(s)
    assert [force for _, force in s.verifier.calls] == [False, False, True]


@pytest.mark.parametrize("why", ["short", "route", "disabled"])
def test_reflection_only_runs_where_the_normal_path_would_run_it(monkeypatch, why):
    s = system([0.2, 0.2])  # the second score is for the closer check that a score under 0.35 triggers
    answer, route = LONG_ANSWER, "local"
    if why == "short":
        answer = "Too short to rewrite."
    elif why == "route":
        route = "summarize"
    else:
        monkeypatch.setattr(config, "ENABLE_REFLECTION", False)
    result = finalize(s, answer=answer, route=route)
    assert s.reflector.calls == 0 and result["revised"] is False


def test_unchanged_text_from_the_reflector_is_not_reported_as_revised():
    s = system([0.2, 0.2], reflector=Reflector(revised=LONG_ANSWER))
    assert finalize(s)["revised"] is False


@pytest.mark.parametrize("answer, checked", [
    ("I don't know. The documents do not mention a share price.", False),
    ("I couldn't find that in your document.", False),
    ("I don't know the exact date, but sales rose sharply.", True),
])
def test_a_plain_i_dont_know_is_not_fact_checked(answer, checked):
    from agents.verifier import VerifierAgent

    agent = VerifierAgent.__new__(VerifierAgent)
    agent.min_overlap = config.VERIFY_MIN_OVERLAP
    calls = []
    agent.llm_check = lambda *a: calls.append(a) or "none"
    result = agent.verify(answer, "Apples were picked in August.", ["a.pdf"], force_llm_check=True)
    assert bool(calls) is checked and (result["confidence"] is not None) is checked


def test_a_greeting_needs_no_search_or_model():
    system = MultiAgentSystem.__new__(MultiAgentSystem)  # anything that searched or called a model would fail
    for hello in ("hi", "Hello there!", "thanks"):
        assert system.ask(hello, memory=MemoryAgent())["sources"] == []
    assert system._greeting_result("hi, what was revenue?", None, MemoryAgent()) is None
