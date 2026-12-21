"""Summaries and comparisons must read the whole file, not just its first pages."""
import random
import re
import threading
import time
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import DeterministicFakeEmbedding

import config
from agents.comparison import ComparisonAgent
from agents.longdoc import WholeFileReader
from agents.summarizer import SummarizerAgent
from graph.workflow import MultiAgentSystem
from vectorstore.chroma_store import VectorStoreManager


class FakeNotes:
    """Stands in for the note-taking chain: records what it was given and returns a short note."""

    def __init__(self, fail_on=None, note_size=40, jitter=False):
        self.calls, self.fail_on, self.note_size, self.jitter = [], fail_on, note_size, jitter
        self._lock = threading.Lock()

    def invoke(self, inputs):
        if self.jitter:
            time.sleep(random.random() * 0.02)  # make parallel calls finish out of order
        if self.fail_on and self.fail_on in inputs["text"]:
            raise RuntimeError("model hiccup")
        with self._lock:
            self.calls.append(inputs)
        first = re.search(r"FACT-\d+", inputs["text"])
        return f"notes on {inputs['label']} starting {first.group(0) if first else '?'} " + "x" * self.note_size


def reader(chain):
    r = WholeFileReader.__new__(WholeFileReader)
    r.chain = chain
    return r


def book(n, size=1000, pages_of=10):
    """n chunks, each opening with a unique marker, 10 chunks to a page."""
    return [
        Document(page_content=f"FACT-{i} " + "word " * (size // 5), metadata={"source_file": "big.pdf", "page": i // pages_of})
        for i in range(n)
    ]


@pytest.fixture(autouse=True)
def small_windows(monkeypatch):
    monkeypatch.setattr(config, "LONGDOC_WINDOW_CHARS", 30000)
    monkeypatch.setattr(config, "LONGDOC_MAX_WINDOWS", 40)
    monkeypatch.setattr(config, "LONGDOC_WORKERS", 4)


def test_a_file_that_fits_is_passed_through_untouched():
    chain = FakeNotes()
    chunks = book(10)
    text, info = reader(chain).read(chunks, "summarize", budget=40000)
    assert chain.calls == [] and info["condensed"] is False
    assert all(f"FACT-{i} " in text for i in range(10))


def test_every_part_of_a_long_file_is_read_exactly_once_and_in_order():
    chain = FakeNotes(jitter=True)
    chunks = book(300)  # about 300,000 characters, 30 pages
    text, info = reader(chain).read(chunks, "summarize", budget=40000)
    sent = "".join(c["text"] for c in chain.calls)
    assert sorted(int(m) for m in re.findall(r"FACT-(\d+) ", sent)) == list(range(300))  # nothing skipped or repeated
    assert info["condensed"] and info["unread_fraction"] == 0 and info["degraded"] == 0
    labels = re.findall(r"^\[(pages? [\d-]+)\]$", text, re.M)
    firsts = [int(re.search(r"\d+", label).group(0)) for label in labels]
    assert firsts == sorted(firsts) and firsts[0] == 0 and "29" in labels[-1]  # the last page is there
    assert len(text) <= 40000


def test_a_failed_note_falls_back_to_the_start_of_that_part_and_says_so():
    chain = FakeNotes(fail_on="FACT-150 ")
    text, info = reader(chain).read(book(300), "summarize", budget=40000)
    assert info["degraded"] == 1
    assert "could not be condensed" in text
    assert text.count("FACT-") >= 8  # the other parts still contributed their notes


def test_notes_that_ignore_the_size_limit_are_condensed_again_not_dropped():
    chain = FakeNotes(note_size=9000)  # each note far over its share of the budget
    text, info = reader(chain).read(book(300), "summarize", budget=40000)
    assert len(chain.calls) > 10  # a second round ran
    assert len(text) <= 40000 + 2000


def test_a_file_beyond_the_window_limit_says_how_much_was_not_read(monkeypatch):
    monkeypatch.setattr(config, "LONGDOC_MAX_WINDOWS", 4)
    chain = FakeNotes()
    text, info = reader(chain).read(book(300), "summarize", budget=40000)
    assert 0.5 < info["unread_fraction"] < 1
    assert "could not be read" in text and "last part" in text
    assert "FACT-299 " not in "".join(c["text"] for c in chain.calls)


def test_files_without_page_numbers_are_still_read_in_order():
    chunks = [Document(page_content=f"FACT-{i} " + "word " * 200, metadata={"source_file": "n.md"}) for i in range(100)]
    chain = FakeNotes()
    text, _ = reader(chain).read(chunks, "summarize", budget=20000)
    assert re.findall(r"^\[(part \d+ of \d+)\]$", text, re.M)[0].startswith("part 1 of")
    assert sorted(int(m) for m in re.findall(r"FACT-(\d+) ", "".join(c["text"] for c in chain.calls))) == list(range(100))


def test_each_file_gets_its_share_of_the_budget_and_missing_files_are_reported():
    chain = FakeNotes()
    r = reader(chain)
    files = {"a.pdf": book(200), "b.pdf": book(200)}
    context, coverage = r.context_for(["a.pdf", "b.pdf", "gone.pdf"], lambda n, k: files.get(n, []), "compare", 40000, "(none)")
    assert context.count("=== ") == 2 and set(coverage) == {"a.pdf", "b.pdf"}
    assert all(c["condensed"] for c in coverage.values())
    assert r.context_for(["gone.pdf"], lambda n, k: [], "x", 100, "(none)")[0] == "(none)"


def test_summaries_and_comparisons_build_their_context_from_the_whole_file():
    chunks = book(300)
    fetched = []

    def fetch(name, limit):
        fetched.append(limit)
        return chunks

    for agent_cls in (SummarizerAgent, ComparisonAgent):
        agent = agent_cls.__new__(agent_cls)
        agent.reader = reader(FakeNotes())
        agent.retrieval_agent = SimpleNamespace(fetch_file_chunks=fetch)
        context = agent.build_context("summarize it", ["big.pdf"])
        assert "FACT-299" in context or "pages 290-299" in context or "page 29" in context
    assert fetched == [None, None]  # never a chunk limit


def test_the_streamed_path_uses_the_same_whole_file_context():
    system = MultiAgentSystem.__new__(MultiAgentSystem)
    from agents.memory import MemoryAgent
    system.memory = MemoryAgent()
    system.cache_manager = SimpleNamespace(get_response=lambda k: None)
    system._response_key = lambda *a: "k"
    system.router = SimpleNamespace(classify=lambda q: {"route": "summarize", "target_files": ["big.pdf"]})
    system.planner = SimpleNamespace(is_compound=lambda q: False)
    system.retrieval = SimpleNamespace(resolve_target_files=lambda *a, **k: ["big.pdf"])
    system.summarizer = SimpleNamespace(build_context=lambda q, files: "WHOLE FILE CONTEXT", _infer_mode=lambda q: "bullet", chain="chain")
    prep = system.prepare_stream("summarize big.pdf")
    assert prep["context"] == "WHOLE FILE CONTEXT" and prep["route"] == "summarize"


def test_a_files_chunks_come_back_in_the_order_they_were_written(tmp_path):
    """The reader depends on this. Chroma keeps insertion order today; this fails loudly if that ever changes."""
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "long.txt").write_text("\n\n".join(f"Section {i}. " + "filler words here " * 40 for i in range(80)))
    vm = VectorStoreManager(tmp_path / "data", tmp_path / "storage", DeterministicFakeEmbedding(size=16))
    vm.initialize()
    text = "\n".join(c.page_content for c in vm.fetch_file_chunks("long.txt", None))
    assert [int(n) for n in re.findall(r"Section (\d+)\.", text)] == list(range(80))
