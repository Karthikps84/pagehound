import asyncio

from mcp import Client

import mcp_server


def _use(tool, arguments):
    async def run():
        async with Client(mcp_server.server) as client:
            return await client.call_tool(tool, arguments)

    return asyncio.run(run())


class _Reply:
    ok = True

    def __init__(self, body):
        self.body = body

    def json(self):
        return self.body


def test_search_goes_to_the_api_with_the_users_token(monkeypatch):
    sent = {}

    def request(method, url, **kwargs):
        sent.update(method=method, url=url, **kwargs)
        return _Reply({"passages": [{"file": "a.pdf", "page": 2, "text": "apples"}]})

    monkeypatch.setenv("PAGEHOUND_TOKEN", "secret-token")
    monkeypatch.setenv("PAGEHOUND_URL", "http://127.0.0.1:9000/")
    monkeypatch.setattr(mcp_server.requests, "request", request)

    result = _use("search_documents", {"query": "apples", "limit": 3})

    assert not result.is_error and "a.pdf" in result.content[0].text
    assert (sent["method"], sent["url"]) == ("POST", "http://127.0.0.1:9000/search")
    assert sent["headers"] == {"Authorization": "Bearer secret-token"}
    assert sent["json"] == {"query": "apples", "target_files": None, "limit": 3}


def test_without_a_token_the_tool_says_what_to_set(monkeypatch):
    monkeypatch.delenv("PAGEHOUND_TOKEN", raising=False)

    result = _use("list_documents", {})

    assert result.is_error and "PAGEHOUND_TOKEN" in result.content[0].text
