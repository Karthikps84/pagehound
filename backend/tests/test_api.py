import json

import pytest
from fastapi.testclient import TestClient

import config
from api import demo
from api import main as api_main
from api.sessions import sessions
from api.systems import systems


class _Chain:
    def stream(self, inputs):
        yield from ["Hello ", "streamed ", "world"]


class FakeSystem:
    """Stand-in for MultiAgentSystem backed by a real per-user data dir."""

    def __init__(self, data_dir):
        self.data_dir = data_dir
        data_dir.mkdir(parents=True, exist_ok=True)
        self.removed = []
        self.initialized = 0
        # a file whose content starts with b"broken" stands for one nothing can be read from
        self.vs_manager = type("VS", (), {"data_dir": data_dir, "fetch_file_chunks": staticmethod(
            lambda name, n: [] if (data_dir / name).read_bytes().startswith(b"broken") else ["chunk"])})()
        self.retrieval = type(
            "R", (), {"list_known_files": staticmethod(lambda: sorted(p.name for p in data_dir.glob("*") if p.is_file()))}
        )()
        self.stream_mode = "stream"

    def initialize(self, on_progress=None):
        self.initialized += 1

    def remove_document(self, name):
        self.removed.append(name)

    def _result(self, question):
        return {
            "answer": f"answer to: {question}",
            "sources": ["a.pdf"],
            "route": "local",
            "context": "some context",
            "dataframe": None,
            "verification": {"confidence": 0.8},
            "max_score": 0.9,
            "docs": [],
            "execution_plan": {"rationale": "", "target_files": [], "steps": []},
            "citations": ["a.pdf"],
            "confidence": 0.8,
            "execution_time": 0.1,
            "cache_hits": {},
            "token_usage": {},
            "trace": [],
            "agent_outputs": {},
        }

    def ask(self, question, target_files=None, forced_route=None, memory=None):
        return self._result(question)

    def prepare_stream(self, question, target_files=None, forced_route=None, memory=None):
        if self.stream_mode == "stream":
            return {"streamable": True, "route": "local", "sources": ["a.pdf"], "context": "ctx",
                    "chain": _Chain(), "inputs": {}, "docs": []}
        return {"streamable": False, "route": "planner"}

    def finalize(self, question, answer, route, sources, context="", target_files=None, forced_route=None, memory=None):
        r = self._result(question)
        r.update(answer=answer, route=route, sources=sources)
        return r

    def answer_about_uploaded_image(self, image_bytes, question, mime="image/png", memory=None):
        base = self._result(question or "[image]")
        base["route"] = "image"
        return base

    def analyze_uploaded_image(self, image_bytes, memory=None, run_vlm_description=True):
        base = self._result("[vision analysis]")
        base["route"] = "vision_analysis"
        return base

    vision_analysis = None


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "USERS_ROOT", tmp_path / "users")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "shared_data")
    fakes = {}

    def fake_get(user):
        if user.id not in fakes:
            fakes[user.id] = FakeSystem(user.data_dir)
        return fakes[user.id]

    monkeypatch.setattr(systems, "get", fake_get)
    sessions._sessions.clear()
    api_main._new_space_attempts.clear()
    demo._site.update(day="", used=0)
    monkeypatch.setattr(config, "DEMO_MODE", False)
    with TestClient(api_main.app) as c:
        c.fakes = fakes
        yield c


def _visitor(client):
    r = client.post("/auth/guest")
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_health_ok(client):
    body = client.get("/health").json()
    assert body == {"status": "ok", "initialized": True}


def test_endpoints_require_a_space_token(client):
    assert client.get("/files").status_code == 401
    assert client.post("/sessions").status_code == 401
    assert client.post("/sample").status_code == 401
    assert client.post("/ask", json={"session_id": "x", "question": "hi"}).status_code == 401
    assert client.get("/files", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_there_are_no_accounts(client):
    body = {"username": "alice", "password": "correct horse"}
    assert client.post("/auth/register", json=body).status_code == 404
    assert client.post("/auth/login", json=body).status_code == 404


def test_a_new_space_starts_empty(client, tmp_path):
    (tmp_path / "shared_data").mkdir()
    (tmp_path / "shared_data" / "sample.md").write_text("# sample")
    (tmp_path / "shared_data" / "owners-private-notes.md").write_text("mine")
    assert client.get("/files", headers=_visitor(client)).json()["files"] == []


def test_sample_is_added_only_when_asked_for_and_only_to_that_visitor(client, tmp_path):
    (tmp_path / "shared_data").mkdir()
    (tmp_path / "shared_data" / "sample.md").write_text("# sample")
    curious, other = _visitor(client), _visitor(client)
    assert client.post("/sample", headers=curious).json()["saved"] == ["sample.md"]
    assert client.get("/files", headers=curious).json()["files"] == ["sample.md"]
    assert client.get("/files", headers=other).json()["files"] == []


def test_server_without_a_sample_says_so(client):
    assert client.post("/sample", headers=_visitor(client)).status_code == 404


def test_expired_token_rejected(client):
    from api.auth import issue_token, new_space

    token = issue_token(new_space(), ttl=-10)
    assert client.get("/files", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_token_for_a_space_that_is_gone_is_rejected(client):
    from api.auth import User, issue_token

    token = issue_token(User(id="guest-never-existed"))
    assert client.get("/files", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    assert not (config.USERS_ROOT / "guest-never-existed").exists()


def test_list_files(client):
    headers = _visitor(client)
    client.get("/files", headers=headers)  # creates the fake system
    fake = next(iter(client.fakes.values()))
    (fake.data_dir / "a.pdf").write_bytes(b"x")
    (fake.data_dir / ".DS_Store").write_bytes(b"x")
    body = client.get("/files", headers=headers).json()
    assert body["files"] == ["a.pdf"]
    assert body["details"][0]["kind"] == "pdf"


def test_ask_returns_answer(client):
    headers = _visitor(client)
    sid = client.post("/sessions", headers=headers).json()["session_id"]
    body = client.post("/ask", json={"session_id": sid, "question": "What is X?"}, headers=headers).json()
    assert body["answer"] == "answer to: What is X?"
    assert body["route"] == "local"


def test_ask_creates_session_on_the_fly_if_unknown(client):
    headers = _visitor(client)
    resp = client.post("/ask", json={"session_id": "does-not-exist-yet", "question": "hi"}, headers=headers)
    assert resp.status_code == 200


def _parse_sse(text):
    events = []
    for block in text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))
    return events


def test_ask_stream_sends_tokens_then_done(client):
    headers = _visitor(client)
    r = client.post("/ask/stream", json={"session_id": "s", "question": "hi"}, headers=headers)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    events = _parse_sse(r.text)
    names = [e for e, _ in events]
    assert names[0] == "meta" and names[-1] == "done"
    assert "".join(d["t"] for e, d in events if e == "token") == "Hello streamed world"
    done = events[-1][1]
    assert done["answer"] == "Hello streamed world"
    assert done["route"] == "local"


def test_ask_stream_falls_back_to_done_only(client):
    headers = _visitor(client)
    client.get("/files", headers=headers)
    next(iter(client.fakes.values())).stream_mode = "none"
    events = _parse_sse(client.post("/ask/stream", json={"session_id": "s", "question": "hi"}, headers=headers).text)
    assert [e for e, _ in events] == ["done"]
    assert events[0][1]["answer"] == "answer to: hi"


def test_ask_image(client):
    headers = _visitor(client)
    sid = client.post("/sessions", headers=headers).json()["session_id"]
    files = {"file": ("test.png", b"fake-bytes", "image/png")}
    resp = client.post("/ask/image", data={"session_id": sid, "question": "what's this?"}, files=files, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["route"] == "image"


def test_ask_vision_analysis(client):
    headers = _visitor(client)
    sid = client.post("/sessions", headers=headers).json()["session_id"]
    files = {"file": ("test.png", b"fake-bytes", "image/png")}
    resp = client.post("/ask/vision-analysis", data={"session_id": sid}, files=files, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["route"] == "vision_analysis"


def test_upload_saves_supported_file_into_user_dir(client):
    headers = _visitor(client)
    files = {"files": ("note.txt", b"hello world", "text/plain")}
    body = client.post("/upload", files=files, headers=headers).json()
    assert body["saved"] == ["note.txt"] and body["skipped"] == []
    fake = next(iter(client.fakes.values()))
    assert (fake.data_dir / "note.txt").read_bytes() == b"hello world"
    assert fake.initialized == 1


def test_upload_skips_unsupported_extension(client):
    headers = _visitor(client)
    files = {"files": ("script.exe", b"binary", "application/octet-stream")}
    body = client.post("/upload", files=files, headers=headers).json()
    assert body["saved"] == [] and body["skipped"] == ["script.exe"]


def test_upload_cannot_escape_data_dir(client, tmp_path):
    headers = _visitor(client)
    files = {"files": ("../../evil.txt", b"pwn", "text/plain")}
    body = client.post("/upload", files=files, headers=headers).json()
    assert body["saved"] == ["evil.txt"]
    assert not (tmp_path / "evil.txt").exists()
    fake = next(iter(client.fakes.values()))
    assert (fake.data_dir / "evil.txt").exists()


def test_delete_file(client):
    headers = _visitor(client)
    client.post("/upload", files={"files": ("note.txt", b"hi", "text/plain")}, headers=headers)
    fake = next(iter(client.fakes.values()))
    resp = client.delete("/files/note.txt", headers=headers)
    assert resp.status_code == 200
    assert resp.json() == {"deleted": "note.txt", "files": []}
    assert fake.removed == ["note.txt"]
    assert not (fake.data_dir / "note.txt").exists()
    assert client.delete("/files/note.txt", headers=headers).status_code == 404
    assert client.delete("/files/..%2Fsecret.txt", headers=headers).status_code in (400, 404)


def test_visitors_cannot_see_each_others_files_or_sessions(client):
    alice, bob = _visitor(client), _visitor(client)
    client.post("/upload", files={"files": ("alice-only.txt", b"x", "text/plain")}, headers=alice)
    assert client.get("/files", headers=bob).json()["files"] == []
    assert client.delete("/files/alice-only.txt", headers=bob).status_code == 404
    assert client.get("/files", headers=alice).json()["files"] == ["alice-only.txt"]
    sid = client.post("/sessions", headers=alice).json()["session_id"]
    owners = {k[0] for k in sessions._sessions if k[1] == sid}
    assert len(owners) == 1


# ── hardening ─────────────────────────────────────────────────────────────
def test_creating_spaces_is_rate_limited(client):
    for _ in range(api_main.NEW_SPACES_PER_MINUTE):
        assert client.post("/auth/guest").status_code == 200
    blocked = client.post("/auth/guest")
    assert blocked.status_code == 429
    assert blocked.headers["retry-after"] == "60"


@pytest.mark.parametrize("method", ["ask", "answer_about_uploaded_image", "analyze_uploaded_image"])
def test_internal_errors_are_not_shown_to_the_client(client, monkeypatch, method):
    headers = _visitor(client)

    def boom(*args, **kwargs):
        raise RuntimeError("password for db-prod-7 is hunter2")

    monkeypatch.setattr(FakeSystem, method, boom)
    image = {"file": ("x.png", b"x", "image/png")}
    r = {
        "ask": lambda: client.post("/ask", json={"session_id": "s", "question": "hi"}, headers=headers),
        "answer_about_uploaded_image": lambda: client.post("/ask/image", data={"session_id": "s"}, files=image, headers=headers),
        "analyze_uploaded_image": lambda: client.post("/ask/vision-analysis", data={"session_id": "s"}, files=image, headers=headers),
    }[method]()
    assert r.status_code == 500
    assert "hunter2" not in r.text


@pytest.mark.parametrize("path", ["/ask/image", "/ask/vision-analysis"])
def test_oversized_image_is_rejected(client, monkeypatch, path):
    headers = _visitor(client)
    monkeypatch.setattr(config, "MAX_UPLOAD_MB", 1)
    files = {"file": ("big.png", b"x" * (1024 * 1024 + 1), "image/png")}
    assert client.post(path, data={"session_id": "s"}, files=files, headers=headers).status_code == 413


def test_oversized_document_is_skipped(client, monkeypatch):
    headers = _visitor(client)
    monkeypatch.setattr(config, "MAX_UPLOAD_MB", 1)
    files = {"files": ("big.txt", b"x" * (1024 * 1024 + 1), "text/plain")}
    assert client.post("/upload", files=files, headers=headers).json()["skipped"] == ["big.txt"]


def test_overlong_question_is_rejected(client):
    headers = _visitor(client)
    r = client.post("/ask", json={"session_id": "s", "question": "x" * 8001}, headers=headers)
    assert r.status_code == 422


def test_every_response_carries_a_request_id(client):
    assert len(client.get("/health").headers["x-request-id"]) == 12


def test_session_store_is_bounded():
    from api.sessions import SessionStore

    store = SessionStore(max_sessions=2)
    first = store.create("u")
    store.create("u")
    store.create("u")
    assert len(store._sessions) == 2
    assert ("u", first) not in store._sessions


# ── public demo: limits and cleanup ───────────────────────────────────────
@pytest.fixture
def demo_mode(client, monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", True)
    monkeypatch.setattr(config, "DEMO_MAX_FILES", 2)
    monkeypatch.setattr(config, "DEMO_MAX_QUESTIONS", 3)
    monkeypatch.setattr(config, "DEMO_MAX_QUESTIONS_TOTAL", 5)


def _ask(client, headers):
    return client.post("/ask", json={"session_id": "s", "question": "hi"}, headers=headers)


def _upload(client, headers, *names):
    files = [("files", (n, b"hello", "text/plain")) for n in names]
    return client.post("/upload", files=files, headers=headers)


def test_no_limits_on_your_own_machine(client, monkeypatch):
    monkeypatch.setattr(config, "DEMO_MAX_FILES", 1)
    monkeypatch.setattr(config, "DEMO_MAX_QUESTIONS", 1)
    me = _visitor(client)
    assert _upload(client, me, "a.txt", "b.txt", "c.txt").status_code == 200
    assert [_ask(client, me).status_code for _ in range(4)] == [200] * 4
    assert client.get("/space", headers=me).json()["demo"] is False


def test_demo_limits_questions_per_visitor(client, demo_mode):
    me = _visitor(client)
    assert client.get("/space", headers=me).json() == {
        "demo": True, "max_files": 2, "questions_left": 3, "ttl_hours": 24,
    }
    assert [_ask(client, me).status_code for _ in range(3)] == [200] * 3
    blocked = _ask(client, me)
    assert blocked.status_code == 429 and "all 3 questions" in blocked.json()["detail"]
    assert client.get("/space", headers=me).json()["questions_left"] == 0


@pytest.mark.parametrize("path", ["/ask/stream", "/ask/image", "/ask/vision-analysis"])
def test_every_way_of_asking_counts(client, demo_mode, monkeypatch, path):
    monkeypatch.setattr(config, "DEMO_MAX_QUESTIONS", 0)
    me = _visitor(client)
    if path == "/ask/stream":
        r = client.post(path, json={"session_id": "s", "question": "hi"}, headers=me)
    else:
        r = client.post(path, data={"session_id": "s"}, files={"file": ("x.png", b"x", "image/png")}, headers=me)
    assert r.status_code == 429


def test_demo_has_a_site_wide_daily_limit(client, demo_mode):
    first, second = _visitor(client), _visitor(client)
    assert [_ask(client, first).status_code for _ in range(3)] == [200] * 3
    assert [_ask(client, second).status_code for _ in range(3)] == [200, 200, 429]


def test_demo_limits_files(client, demo_mode):
    me = _visitor(client)
    assert _upload(client, me, "a.txt", "b.txt").status_code == 200
    assert _upload(client, me, "a.txt").status_code == 200  # replacing a file is fine
    blocked = _upload(client, me, "c.txt")
    assert blocked.status_code == 429
    assert client.get("/files", headers=me).json()["files"] == ["a.txt", "b.txt"]


def _space_created(hours_ago):
    import time

    from api.auth import new_space

    user = new_space()
    (user.root / ".created").write_text(str(time.time() - hours_ago * 3600))
    (user.data_dir / "cv.txt").write_text("private")
    return user


def test_cleanup_deletes_only_expired_guest_spaces(client, demo_mode):
    old, recent = _space_created(hours_ago=25), _space_created(hours_ago=23)
    assert demo.delete_expired_spaces() == 1
    assert not old.root.exists()
    assert (recent.data_dir / "cv.txt").exists()


def test_cleanup_never_touches_folders_from_the_old_accounts(client, demo_mode):
    import os

    legacy = config.USERS_ROOT / "3f2a9c0e8b7d4e6f"
    (legacy / "data").mkdir(parents=True)
    (legacy / "data" / "thesis.pdf").write_bytes(b"keep me")
    os.utime(legacy, (0, 0))
    assert demo.delete_expired_spaces() == 0
    assert (legacy / "data" / "thesis.pdf").read_bytes() == b"keep me"


def test_cleanup_does_not_follow_symlinks(client, demo_mode, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("keep me")
    config.USERS_ROOT.mkdir(parents=True, exist_ok=True)
    (config.USERS_ROOT / "guest-link").symlink_to(outside, target_is_directory=True)
    demo.delete_expired_spaces(now=9e12)
    assert (outside / "keep.txt").exists()


def test_nothing_is_deleted_on_your_own_machine(client):
    old = _space_created(hours_ago=24 * 400)
    assert demo.delete_expired_spaces() == 0
    assert (old.data_dir / "cv.txt").exists()


# ── low-confidence answers are flagged ────────────────────────────────────
def _with_confidence(monkeypatch, value):
    original = FakeSystem._result

    def result(self, question):
        r = original(self, question)
        r["confidence"] = value
        return r

    monkeypatch.setattr(FakeSystem, "_result", result)


@pytest.mark.parametrize("confidence,flagged", [(0.2, True), (0.9, False), (None, False)])
def test_answers_that_score_poorly_are_flagged_however_they_were_asked(client, monkeypatch, confidence, flagged):
    _with_confidence(monkeypatch, confidence)
    me = _visitor(client)
    assert _ask(client, me).json()["low_confidence"] is flagged
    streamed = _parse_sse(client.post("/ask/stream", json={"session_id": "s", "question": "hi"}, headers=me).text)
    assert streamed[-1][1]["low_confidence"] is flagged


# ── unreadable files, deleted content, bad requests ───────────────────────
def test_unreadable_upload_is_reported_and_not_kept(client):
    headers = _visitor(client)
    body = client.post("/upload", files={"files": ("bad.pdf", b"broken", "application/pdf")}, headers=headers).json()
    assert body["saved"] == [] and body["failed"] == ["bad.pdf"]
    assert client.get("/files", headers=headers).json()["files"] == []


def test_unreadable_replacement_keeps_the_old_file(client):
    headers = _visitor(client)
    client.post("/upload", files={"files": ("a.txt", b"good", "text/plain")}, headers=headers)
    body = client.post("/upload", files={"files": ("a.txt", b"broken", "text/plain")}, headers=headers).json()
    assert body["failed"] == ["a.txt"]
    assert (next(iter(client.fakes.values())).data_dir / "a.txt").read_bytes() == b"good"


@pytest.mark.parametrize("change", ["delete", "replace"])
def test_chat_history_is_forgotten_when_a_document_goes(client, change):
    mine, other = _visitor(client), _visitor(client)
    client.post("/upload", files={"files": ("a.txt", b"price 37", "text/plain")}, headers=mine)
    for headers in (mine, other):
        client.post("/sessions", headers=headers)
    memories = list(sessions._sessions.values())
    for memory in memories:
        memory.add_turn("price?", "37")
    if change == "delete":
        client.delete("/files/a.txt", headers=mine)
    else:
        client.post("/upload", files={"files": ("a.txt", b"price 40", "text/plain")}, headers=mine)
    assert [bool(m.get_history()) for m in memories] == [False, True]


@pytest.mark.parametrize("body", [{"question": ""}, {"question": "   "},
                                  {"question": "hi", "forced_route": "web"},
                                  {"question": "hi", "forced_route": "nonsense"}])
@pytest.mark.parametrize("path", ["/ask", "/ask/stream"])
def test_bad_questions_are_rejected_not_crashed(client, path, body):
    headers = _visitor(client)
    assert client.post(path, json={"session_id": "s", **body}, headers=headers).status_code == 422


def test_a_busy_model_is_a_503_that_says_so_not_a_500(client, monkeypatch):
    def busy(*args, **kwargs):
        raise Exception("[503] Service Unavailable\ncontent safety screening is temporarily unavailable")

    monkeypatch.setattr(FakeSystem, "answer_about_uploaded_image", busy)
    headers = _visitor(client)
    session = client.post("/sessions", headers=headers).json()["session_id"]
    response = client.post("/ask/image", headers=headers, data={"session_id": session, "question": "what?"},
                           files={"file": ("a.png", b"png", "image/png")})
    assert response.status_code == 503
    assert "busy" in response.json()["detail"]
