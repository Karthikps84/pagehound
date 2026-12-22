"""Regression tests for bugs that only show up once real people use the app."""
from types import SimpleNamespace

import pytest
from langchain_core.embeddings import DeterministicFakeEmbedding

import config
from agents.memory import MemoryAgent
from graph.state import ExecutionStep, SharedAgentState
from graph.workflow import MultiAgentSystem
from orchestration.cache import CacheConfig, CacheManager
from utils import web_search as ws
from vectorstore.chroma_store import VectorStoreManager


# ── routing ───────────────────────────────────────────────────────────────
@pytest.mark.parametrize("agent", ["vision_analysis", "image"])
def test_visual_route_without_a_visual_file_is_answered_from_the_text(agent):
    system = MultiAgentSystem.__new__(MultiAgentSystem)
    system.retrieval = SimpleNamespace(resolve_target_files=lambda *a, **k: ["notes.md"])
    system.vision_analysis = SimpleNamespace(available=True)
    system.image = None
    system.qa = SimpleNamespace(answer_local=lambda q, docs, h: {"answer": "YOLO", "route": "local"})
    system._resolve_doc_context = lambda q, state: SimpleNamespace(max_score=1.0, docs=[])
    state = SharedAgentState(question="Which model draws boxes around objects?")
    result = system._dispatch_step(ExecutionStep(id="1", agent=agent, instruction=state.question), state)
    assert result == {"answer": "YOLO", "route": "local"}


def test_detection_questions_are_not_streamed_as_text_qa():
    system = MultiAgentSystem.__new__(MultiAgentSystem)
    system.cache_manager = _cache()
    system.memory = MemoryAgent()
    system.router = SimpleNamespace(classify=lambda q: {"route": "vision_analysis", "target_files": ["cat.png"]})
    system.planner = SimpleNamespace(is_compound=lambda q: False)
    system.retrieval = SimpleNamespace(list_known_files=lambda: ["cat.png"])
    assert system.prepare_stream("how many objects?") == {"streamable": False, "route": "vision_analysis"}


# ── answer cache ──────────────────────────────────────────────────────────
def _cache():
    return CacheManager(CacheConfig(60, 60, 60, 16, 16, 16))


def _system_answering_from_history():
    system = MultiAgentSystem.__new__(MultiAgentSystem)
    system.cache_manager = _cache()
    system.memory = MemoryAgent()

    def invoke(payload):
        shared = payload["shared"]
        topic = shared.history[-1][0] if shared.history else "nothing"
        shared.answer = f"more about {topic}"
        return {"shared": shared}

    system.graph = SimpleNamespace(invoke=invoke)
    return system


def test_follow_up_is_not_answered_from_another_conversation():
    system = _system_answering_from_history()
    cricket, tennis = MemoryAgent(), MemoryAgent()
    cricket.add_turn("cricket", "a sport")
    tennis.add_turn("tennis", "a sport")
    assert system.ask("explain more about it", memory=cricket)["answer"] == "more about cricket"
    assert system.ask("explain more about it", memory=tennis)["answer"] == "more about tennis"


def test_cached_first_answer_still_becomes_part_of_the_conversation():
    system = _system_answering_from_history()
    system.ask("what is this?", memory=MemoryAgent())
    second = MemoryAgent()
    system.ask("what is this?", memory=second)
    assert second.get_history() == [("what is this?", "more about nothing")]


# ── indexing ──────────────────────────────────────────────────────────────
class FlakyEmbeddings(DeterministicFakeEmbedding):
    def embed_documents(self, texts):
        if any("bravo" in t for t in texts):
            raise RuntimeError("429 Too Many Requests")
        return super().embed_documents(texts)


def _manager(tmp_path, embeddings):
    return VectorStoreManager(tmp_path / "data", tmp_path / "storage", embeddings)


def test_file_that_failed_to_embed_is_retried_next_time(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "EMBED_BATCH_SIZE", 1)
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "a.txt").write_text("alpha " * 50)
    (tmp_path / "data" / "b.txt").write_text("bravo " * 50)

    broken = _manager(tmp_path, FlakyEmbeddings(size=16))
    broken.initialize()
    assert "b.txt" not in broken._load_manifest()

    chunks = _manager(tmp_path, DeterministicFakeEmbedding(size=16)).initialize()
    assert sorted(c.metadata["source_file"] for c in chunks) == ["a.txt", "b.txt"]


def test_changing_the_embedding_model_rebuilds_the_index(tmp_path, monkeypatch):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "a.txt").write_text("alpha " * 50)
    monkeypatch.setattr(config, "EMBEDDING_MODEL", "retired-model")
    _manager(tmp_path, DeterministicFakeEmbedding(size=16)).initialize()

    monkeypatch.setattr(config, "EMBEDDING_MODEL", "new-model")
    manager = _manager(tmp_path, DeterministicFakeEmbedding(size=32))
    chunks = manager.initialize()
    assert [c.metadata["source_file"] for c in chunks] == ["a.txt"]
    stored = manager.vectorstore.get(include=["embeddings"])["embeddings"]
    assert [len(v) for v in stored] == [32]


# ── web fallback ──────────────────────────────────────────────────────────
def test_web_fallback_is_optional(monkeypatch):
    monkeypatch.delenv("SERPER_API_KEY", raising=False)
    ws._get_api_key.cache_clear()
    assert ws.web_search("anything") == []


def test_web_fallback_survives_a_revoked_key(monkeypatch):
    def forbidden(*a, **k):
        raise ws.requests.exceptions.HTTPError("403 Forbidden")

    monkeypatch.setenv("SERPER_API_KEY", "revoked")
    monkeypatch.setattr(ws.requests, "post", forbidden)
    ws._get_api_key.cache_clear()
    assert ws.web_search("anything") == []
    ws._get_api_key.cache_clear()
