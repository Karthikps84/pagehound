"""The two ways to read the library without asking a question: fetch a file, or search for passages."""
import fitz
from fastapi.testclient import TestClient

import config
from api import main as api_main
from loaders.document_loader import load_documents
from tests.fakes import CitingModel, WordEmbeddings
import graph.workflow as workflow


def _visitor(client):
    token = client.post("/auth/guest").json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_pdf_pages_are_numbered_from_one(tmp_path):
    pdf = fitz.open()
    for text in ("The first page talks about pears and their long history in the valley.",
                 "The second page talks about apples and how many crates were packed."):
        pdf.new_page().insert_text((72, 90), text)
    pdf.save(tmp_path / "two.pdf")

    pages = {d.metadata["page"]: d.page_content for d in load_documents(tmp_path)}

    assert set(pages) == {1, 2} and "apples" in pages[2]


def test_a_visitor_can_fetch_and_search_only_their_own_files(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "USERS_ROOT", tmp_path / "users")
    monkeypatch.setattr(workflow, "ChatNVIDIA", lambda **kwargs: CitingModel(responses=["unused"]))
    monkeypatch.setattr(workflow, "make_embeddings", lambda api_key: WordEmbeddings())
    client = TestClient(api_main.app)
    mine, theirs = _visitor(client), _visitor(client)
    client.post("/upload", headers=mine, files={"files": ("notes.md", b"Apples are stored cold.", "text/markdown")})

    content = client.get("/files/notes.md/content", headers=mine)
    assert content.content == b"Apples are stored cold."
    assert content.headers["content-disposition"].startswith("attachment")
    assert client.get("/files/notes.md/content", headers=theirs).status_code == 404
    assert client.get("/files/notes.md/content").status_code == 401

    found = client.post("/search", headers=mine, json={"query": "how are apples stored"}).json()["passages"]
    assert found == [{"file": "notes.md", "page": None, "text": "Apples are stored cold."}]
    assert client.post("/search", headers=theirs, json={"query": "apples"}).json()["passages"] == []
