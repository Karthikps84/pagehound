from __future__ import annotations

import asyncio
import base64
import json
import os
import shutil
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

import config
from orchestration.nvidia_retry import is_model_busy
from utils.logger import get_logger
from utils.uploads import resolve_data_file, safe_filename, save_upload_bytes

from api import demo
from api.auth import AuthError, User, decode_token, issue_token, new_space
from api.schemas import (
    AskRequest,
    AskResponse,
    DeleteResponse,
    FileInfo,
    FilesResponse,
    GuestResponse,
    HealthResponse,
    Passage,
    SearchRequest,
    SearchResponse,
    SessionCreateResponse,
    SpaceResponse,
    UploadResponse,
)
from api.sessions import sessions
from api.systems import systems

logger = get_logger("api")


async def _cleanup_forever():
    while True:
        try:
            await run_in_threadpool(demo.delete_expired_spaces)
        except Exception:
            logger.exception("Cleaning up expired guest spaces failed")
        await asyncio.sleep(600)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not os.getenv("NVIDIA_API_KEY"):
        raise EnvironmentError("NVIDIA_API_KEY must be set in your .env file")
    cleanup = asyncio.create_task(_cleanup_forever()) if config.DEMO_MODE else None
    yield
    if cleanup:
        cleanup.cancel()
        with suppress(asyncio.CancelledError):
            await cleanup
    systems.clear()


app = FastAPI(title="PageHound API", version="2.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:3000").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)

_bearer = HTTPBearer(auto_error=False)

NEW_SPACES_PER_MINUTE = 30
_new_space_attempts: defaultdict[str, deque] = defaultdict(deque)


def rate_limit_new_spaces(request: Request) -> None:
    # shortcut: in-process and per client IP; move to Redis or the proxy when running more than one replica
    now = time.monotonic()
    attempts = _new_space_attempts[request.client.host if request.client else "unknown"]
    while attempts and now - attempts[0] > 60:
        attempts.popleft()
    if len(attempts) >= NEW_SPACES_PER_MINUTE:
        raise HTTPException(status_code=429, detail="Too many attempts. Try again in a minute.",
                            headers={"Retry-After": "60"})
    attempts.append(now)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    request_id = uuid.uuid4().hex[:12]
    start = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    logger.info("%s %s %s %.0fms request_id=%s", request.method, request.url.path, response.status_code,
                (time.perf_counter() - start) * 1000, request_id)
    return response


def _upload_limit() -> int:
    return config.MAX_UPLOAD_MB * 1024 * 1024


async def _read_image(file: UploadFile) -> bytes:
    data = await file.read(_upload_limit() + 1)
    if len(data) > _upload_limit():
        raise HTTPException(status_code=413, detail=f"Image is larger than {config.MAX_UPLOAD_MB} MB")
    return data


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> User:
    if creds is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        return decode_token(creds.credentials)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


def asking_user(user: User = Depends(current_user)) -> User:
    """A visitor who is about to spend a model call."""
    try:
        demo.spend_question(user)
    except demo.LimitReached as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    return user


def _serialize_docs(docs: list) -> list[dict]:
    return [{"content": d.page_content, "metadata": d.metadata} for d in docs]


def _serialize_dataframe(df) -> list[dict] | None:
    if df is None:
        return None
    if hasattr(df, "to_dict"):
        return df.to_dict(orient="records")
    return None


def _normalize_result(result: dict) -> dict:
    # langchain_core >=1.x can return `answer` as a TextAccessor (a str
    # subclass that's also callable) rather than a plain str; Pydantic's
    # serializer rejects it, so coerce explicitly.
    result = dict(result)
    if "answer" in result and result["answer"] is not None:
        result["answer"] = str(result["answer"])
    # agent_outputs is self-referential (see api/schemas.py); never serialized.
    result.pop("agent_outputs", None)
    return result


def _finish(result: dict, docs=None) -> dict:
    result = _normalize_result(result)
    confidence = result.get("confidence")
    result["low_confidence"] = confidence is not None and confidence < config.FINAL_VERIFICATION_CONFIDENCE_THRESHOLD
    result["docs"] = _serialize_docs(docs if docs is not None else (result.get("docs") or []))
    result["dataframe"] = _serialize_dataframe(result.get("dataframe"))
    return result


BUSY = "The AI model is busy right now. Please try again in a moment."


def _failed(exc: Exception) -> HTTPException:
    if is_model_busy(exc):
        return HTTPException(status_code=503, detail=BUSY, headers={"Retry-After": "10"})
    return HTTPException(status_code=500, detail="Something went wrong on the server. Please try again.")


def _data_dir(system):
    return system.vs_manager.data_dir


# ── public ────────────────────────────────────────────────────────────────
@app.get("/health", response_model=HealthResponse)
def health():
    return HealthResponse(status="ok", initialized=True)


@app.post("/auth/guest", response_model=GuestResponse, dependencies=[Depends(rate_limit_new_spaces)])
def guest():
    """A new, empty, private space. The web app calls this once per browser; there is nothing to sign up for."""
    return GuestResponse(token=issue_token(new_space()))


# ── needs a space token ───────────────────────────────────────────────────
@app.get("/space", response_model=SpaceResponse)
def space(user: User = Depends(current_user)):
    if not config.DEMO_MODE:
        return SpaceResponse(demo=False)
    return SpaceResponse(
        demo=True,
        max_files=config.DEMO_MAX_FILES,
        questions_left=demo.questions_left(user),
        ttl_hours=config.DEMO_TTL_HOURS,
    )


@app.post("/sample", response_model=UploadResponse)
def add_sample(user: User = Depends(current_user)):
    """Put the sample document into this visitor's space. Only happens when they ask for it."""
    sample = config.DATA_DIR / "sample.md"
    if not sample.is_file():
        raise HTTPException(status_code=404, detail="This server has no sample document")
    system = systems.get(user)
    with systems.lock_for(user):
        try:
            demo.check_file_count(user, {sample.name})
        except demo.LimitReached as exc:
            raise HTTPException(status_code=429, detail=str(exc)) from exc
        shutil.copy(sample, _data_dir(system) / sample.name)
        system.initialize()
    return UploadResponse(saved=[sample.name], skipped=[], files_indexed=len(system.retrieval.list_known_files()))


@app.post("/sessions", response_model=SessionCreateResponse)
def create_session(user: User = Depends(current_user)):
    return SessionCreateResponse(session_id=sessions.create(user.id))


@app.get("/files", response_model=FilesResponse)
def list_files(user: User = Depends(current_user)):
    system = systems.get(user)
    names = [
        n for n in system.retrieval.list_known_files()
        if (_data_dir(system) / n).suffix.lower() in config.SUPPORTED_EXTENSIONS
    ]
    details = []
    for n in names:
        p = _data_dir(system) / n
        ext = p.suffix.lower()
        kind = "image" if ext in config.IMAGE_EXTENSIONS else (ext.lstrip(".") or "file")
        details.append(FileInfo(name=n, size_bytes=p.stat().st_size if p.exists() else 0, kind=kind))
    return FilesResponse(files=names, details=details)


@app.post("/upload", response_model=UploadResponse)
async def upload(files: list[UploadFile] = File(...), user: User = Depends(current_user)):
    system = await run_in_threadpool(systems.get, user)
    saved, skipped, failed = [], [], []
    contents = [(f.filename or "upload", await f.read(_upload_limit() + 1)) for f in files]

    def work():
        with systems.lock_for(user):
            demo.check_file_count(user, {safe_filename(name) for name, _ in contents})
            previous = {}  # what each saved name held before, or None for a new file
            for name, content in contents:
                path = resolve_data_file(safe_filename(name), _data_dir(system))
                before = path.read_bytes() if path else None
                if save_upload_bytes(name, content, _data_dir(system)):
                    saved.append(safe_filename(name))
                    previous.setdefault(saved[-1], before)
                else:
                    skipped.append(name)
            if not saved:
                return
            system.initialize()
            if any(before is not None for before in previous.values()):
                sessions.forget(user.id)
            failed.extend(n for n in previous if not system.vs_manager.fetch_file_chunks(n, 1))
            for name in failed:
                saved[:] = [n for n in saved if n != name]
                if previous[name] is None:
                    (_data_dir(system) / name).unlink(missing_ok=True)
                    system.remove_document(name)
                else:  # keep the version that could be read
                    (_data_dir(system) / name).write_bytes(previous[name])
                    system.initialize()

    try:
        await run_in_threadpool(work)
    except demo.LimitReached as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Reindex after upload failed")
        raise HTTPException(status_code=500, detail="Files were saved but indexing failed. Please try again.") from exc

    return UploadResponse(saved=saved, skipped=skipped, failed=failed, files_indexed=len(system.retrieval.list_known_files()))


@app.get("/files/{name}/content")
def file_content(name: str, user: User = Depends(current_user)):
    """The uploaded file itself, so the web app can show the page an answer cites."""
    if safe_filename(name) != name:
        raise HTTPException(status_code=400, detail="Invalid file name")
    stored = next((p.name for p in Path(user.data_dir).glob("*") if p.name == name), None)
    path = resolve_data_file(stored, user.data_dir) if stored else None
    if path is None:
        raise HTTPException(status_code=404, detail="File not found")
    # Always a download: a browser must never render an upload as a page of this site.
    return FileResponse(path, filename=path.name, media_type="application/octet-stream",
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})


@app.post("/search", response_model=SearchResponse)
def search(request: SearchRequest, user: User = Depends(asking_user)):
    """The passages closest to a query, with no model writing an answer. Used by the MCP server."""
    system = systems.get(user)
    try:
        found = system.retrieval.pipeline.retrieve(
            question=request.query, source_filter=request.target_files, final_k=request.limit,
        )
    except Exception as exc:
        logger.exception("search failed")
        raise _failed(exc) from exc
    passages = []
    for doc in found.docs:
        page = doc.metadata.get("page")
        name = doc.metadata.get("source_file", "unknown")
        passages.append(Passage(file=name, page=page if name.lower().endswith(".pdf") else None, text=doc.page_content))
    return SearchResponse(passages=passages)


@app.delete("/files/{name}", response_model=DeleteResponse)
def delete_file(name: str, user: User = Depends(current_user)):
    if safe_filename(name) != name:
        raise HTTPException(status_code=400, detail="Invalid file name")
    system = systems.get(user)
    path = _data_dir(system) / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    with systems.lock_for(user):
        path.unlink()
        system.remove_document(name)
        sessions.forget(user.id)
    remaining = [
        n for n in system.retrieval.list_known_files()
        if (_data_dir(system) / n).suffix.lower() in config.SUPPORTED_EXTENSIONS
    ]
    return DeleteResponse(deleted=name, files=remaining)


@app.post("/ask", response_model=AskResponse)
def ask(request: AskRequest, user: User = Depends(asking_user)):
    system = systems.get(user)
    memory = sessions.get(request.session_id, user.id)
    try:
        result = system.ask(
            question=request.question,
            target_files=request.target_files,
            forced_route=request.forced_route,
            memory=memory,
        )
    except Exception as exc:
        logger.exception("ask() failed")
        raise _failed(exc) from exc
    return AskResponse(**_finish(result))


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


@app.post("/ask/stream")
def ask_stream(request: AskRequest, user: User = Depends(asking_user)):
    """Server-sent events: `meta`, many `token`, then `done` (full AskResponse).
    Routes that can't stream (planner, table, image, cache hits) send only `done`."""
    system = systems.get(user)
    memory = sessions.get(request.session_id, user.id)

    def events():
        t0 = time.time()
        try:
            prep = system.prepare_stream(
                request.question,
                target_files=request.target_files,
                forced_route=request.forced_route,
                memory=memory,
            )
            if prep.get("cached"):
                yield _sse("done", AskResponse(**_finish(prep["result"])).model_dump())
            elif prep.get("streamable"):
                yield _sse("meta", {"route": prep["route"], "sources": prep["sources"]})
                answer = ""
                for chunk in prep["chain"].stream(prep["inputs"]):
                    text = str(chunk)
                    answer += text
                    yield _sse("token", {"t": text})
                result = system.finalize(
                    request.question, answer, prep["route"], prep["sources"],
                    context=prep.get("context", ""),
                    target_files=request.target_files,
                    forced_route=request.forced_route,
                    memory=memory,
                )
                result = _finish(result, docs=prep.get("docs") or [])
                result["execution_time"] = round(time.time() - t0, 3)
                yield _sse("done", AskResponse(**result).model_dump())
            else:
                result = system.ask(
                    question=request.question,
                    target_files=request.target_files,
                    forced_route=request.forced_route,
                    memory=memory,
                )
                yield _sse("done", AskResponse(**_finish(result)).model_dump())
        except Exception as exc:
            logger.exception("ask/stream failed")
            yield _sse("error", {"detail": BUSY if is_model_busy(exc) else "Request failed"})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/ask/image", response_model=AskResponse)
async def ask_image(
    session_id: str = Form(...),
    question: str = Form(""),
    file: UploadFile = File(...),
    user: User = Depends(asking_user),
):
    system = await run_in_threadpool(systems.get, user)
    memory = sessions.get(session_id, user.id)
    image_bytes = await _read_image(file)
    try:
        result = await run_in_threadpool(
            system.answer_about_uploaded_image,
            image_bytes=image_bytes,
            question=question,
            mime=file.content_type or "image/png",
            memory=memory,
        )
    except Exception as exc:
        logger.exception("ask/image failed")
        raise _failed(exc) from exc
    return AskResponse(**_finish(result, docs=[]))


@app.post("/ask/vision-analysis", response_model=AskResponse)
async def ask_vision_analysis(
    session_id: str = Form(...),
    file: UploadFile = File(...),
    user: User = Depends(asking_user),
):
    system = await run_in_threadpool(systems.get, user)
    memory = sessions.get(session_id, user.id)
    image_bytes = await _read_image(file)
    try:
        result = await run_in_threadpool(system.analyze_uploaded_image, image_bytes=image_bytes, memory=memory)
    except Exception as exc:
        logger.exception("ask/vision-analysis failed")
        raise _failed(exc) from exc

    result = _finish(result, docs=[])
    try:
        annotated = system.vision_analysis.annotated_image_bytes(image_bytes) if system.vision_analysis else None
        if annotated:
            result["annotated_image"] = "data:image/png;base64," + base64.b64encode(annotated).decode()
    except Exception:
        logger.exception("annotated image failed")
    return AskResponse(**result)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request, exc):
    logger.exception("Unhandled exception")
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})
