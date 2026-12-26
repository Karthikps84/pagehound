import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from langchain_nvidia_ai_endpoints import NVIDIAEmbeddings

from orchestration import nvidia_retry


def _server(statuses):
    """Answers each POST with the next status; 200 carries one embedding."""
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            status = statuses[min(len(seen), len(statuses) - 1)]
            seen.append(status)
            body = b'{"data":[{"embedding":[1.0],"index":0}]}' if status == 200 else b'{"detail":"busy"}'
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, seen


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(nvidia_retry, "BACKOFF_SECONDS", 0)
    nvidia_retry.install()


def _client(server):
    return NVIDIAEmbeddings(model="any-model", base_url=f"http://127.0.0.1:{server.server_port}/v1")


def test_a_busy_reply_is_retried():
    server, seen = _server([429, 503, 200])
    try:
        assert _client(server).embed_query("hello") == [1.0]
        assert seen == [429, 503, 200]
    finally:
        server.shutdown()


def test_a_model_that_stays_busy_is_recognised():
    server, seen = _server([503])
    try:
        with pytest.raises(Exception) as error:
            _client(server).embed_query("hello")
        assert nvidia_retry.is_model_busy(error.value)
        assert len(seen) == nvidia_retry.RETRIES + 1
    finally:
        server.shutdown()


def test_other_errors_are_not_called_busy():
    assert not nvidia_retry.is_model_busy(Exception("[401] Unauthorized"))
    assert not nvidia_retry.is_model_busy(ValueError("page 503 is missing"))
