from types import SimpleNamespace

import pytest

import config
from vectorstore import embeddings


def _fake_post(calls, ok=True, short=False):
    def post(url, headers, json, timeout):
        calls.append(json["text"])
        data = [[float(t)] for t in json["text"]][1 if short else 0:]
        return SimpleNamespace(ok=ok, status_code=200 if ok else 429, text="daily limit reached",
                               json=lambda: {"result": {"data": data}})
    return post


def _client():
    return embeddings.CloudflareEmbeddings("acc", "token", "@cf/baai/bge-m3")


def test_cloudflare_batches_and_keeps_order(monkeypatch):
    calls = []
    monkeypatch.setattr(embeddings.requests, "post", _fake_post(calls))
    monkeypatch.setattr(config, "EMBED_BATCH_SIZE", 2)
    assert _client().embed_documents(["1", "2", "3", "4", "5"]) == [[1.0], [2.0], [3.0], [4.0], [5.0]]
    assert calls == [["1", "2"], ["3", "4"], ["5"]]
    assert _client().embed_query("7") == [7.0]


def test_cloudflare_errors_carry_the_reason(monkeypatch):
    monkeypatch.setattr(embeddings.requests, "post", _fake_post([], ok=False))
    with pytest.raises(RuntimeError, match="429.*daily limit"):
        _client().embed_query("1")


def test_cloudflare_rejects_a_missing_vector(monkeypatch):
    monkeypatch.setattr(embeddings.requests, "post", _fake_post([], short=True))
    with pytest.raises(RuntimeError, match="1 vectors for 2 texts"):
        _client().embed_documents(["1", "2"])
