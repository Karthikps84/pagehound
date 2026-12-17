"""On a public demo, a visitor's question must never be sent to a web search engine."""
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import config
from graph import workflow
from graph.state import ExecutionStep, SharedAgentState
from graph.workflow import MultiAgentSystem
from utils import web_search as ws

NOT_FOUND = "I couldn't find that in your document."


@pytest.fixture(autouse=True)
def demo_mode(monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", True)


@pytest.fixture
def system():
    """A system whose retrieval finds nothing relevant, the case that used to fall back to the web."""
    system = MultiAgentSystem.__new__(MultiAgentSystem)
    system.qa = MagicMock()
    system.retrieval = MagicMock()
    system.retrieval.pipeline.retrieve.return_value = SimpleNamespace(
        docs=[], max_score=0.0, cache_hit=False, query="what is her phone number"
    )
    system.retrieval.pipeline.context_builder.build.return_value = ""
    return system


def test_search_function_makes_no_request(monkeypatch):
    post = MagicMock()
    monkeypatch.setattr(ws.requests, "post", post)
    assert ws.web_search("what is her phone number") == []
    post.assert_not_called()


def test_normal_answer_says_not_found(system):
    state = SharedAgentState(question="what is her phone number")
    result = system._dispatch_step(ExecutionStep(id="1", agent="qa", instruction=state.question), state)
    assert result["answer"] == NOT_FOUND
    system.qa.answer_web.assert_not_called()


def test_streamed_path_hands_over_to_the_normal_one(system, monkeypatch):
    search = MagicMock()
    monkeypatch.setattr(workflow, "web_search", search)
    system.cache_manager = MagicMock()
    system.cache_manager.get_response.return_value = None
    system._response_key = lambda *a: "key"
    system.router = MagicMock()
    system.router.classify.return_value = {"route": "qa", "target_files": []}
    system.planner = MagicMock()
    system.planner.is_compound.return_value = False
    memory = MagicMock()
    memory.get_history.return_value = []
    memory.cache_get.return_value = None
    prep = system.prepare_stream("what is her phone number", memory=memory)
    assert prep == {"streamable": False, "route": "local"}
    search.assert_not_called()


def test_self_hosted_still_falls_back_to_the_web(system, monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", False)
    system.qa.answer_web.return_value = {"answer": "from the web", "route": "web"}
    state = SharedAgentState(question="what is her phone number")
    result = system._dispatch_step(ExecutionStep(id="1", agent="qa", instruction=state.question), state)
    assert result["route"] == "web"
