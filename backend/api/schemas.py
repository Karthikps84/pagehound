from typing import Any, Literal, Optional

# pyrefly: ignore[missing-import]
from pydantic import BaseModel, Field


class GuestResponse(BaseModel):
    token: str


class SpaceResponse(BaseModel):
    demo: bool
    max_files: Optional[int] = None
    questions_left: Optional[int] = None
    ttl_hours: Optional[int] = None


class SessionCreateResponse(BaseModel):
    session_id: str


class AskRequest(BaseModel):
    session_id: str
    question: str = Field(max_length=8000, pattern=r"\S")  # at least one visible character
    target_files: Optional[list[str]] = None
    forced_route: Optional[Literal["qa", "summarize", "compare", "table", "code", "image", "vision_analysis"]] = None


class SearchRequest(BaseModel):
    query: str = Field(max_length=8000, pattern=r"\S")
    target_files: Optional[list[str]] = None
    limit: int = Field(default=5, ge=1, le=20)


class Passage(BaseModel):
    file: str
    page: Optional[int] = None  # PDFs only, 1 is the first page
    text: str


class SearchResponse(BaseModel):
    passages: list[Passage]


class AskResponse(BaseModel):
    answer: str
    sources: list[str] = Field(default_factory=list)
    route: str = ""
    context: str = ""
    dataframe: Any = None
    verification: Optional[dict] = None
    max_score: float = 0.0
    docs: list = Field(default_factory=list)
    execution_plan: dict = Field(default_factory=dict)
    citations: list[str] = Field(default_factory=list)
    confidence: Optional[float] = None
    low_confidence: bool = False  # the answer scored poorly against its sources: tell the reader to check them
    revised: bool = False  # the answer was rewritten after it streamed, because the first version scored poorly
    execution_time: float = 0.0
    cache_hits: dict = Field(default_factory=dict)
    token_usage: dict = Field(default_factory=dict)
    trace: list = Field(default_factory=list)
    annotated_image: Optional[str] = None  # data URL of detection boxes (vision-analysis only)
    # agent_outputs intentionally omitted: MultiAgentSystem.ask()'s result
    # dict is self-referential (the "verify" step's recorded output embeds
    # the full to_result() dict, which contains agent_outputs again), so it
    # isn't JSON-serializable and isn't useful to a frontend anyway.


class HealthResponse(BaseModel):
    status: str
    initialized: bool


class FileInfo(BaseModel):
    name: str
    size_bytes: int
    kind: str


class FilesResponse(BaseModel):
    files: list[str]
    details: list[FileInfo] = Field(default_factory=list)


class UploadResponse(BaseModel):
    saved: list[str]
    skipped: list[str]
    failed: list[str] = Field(default_factory=list)  # supported type, but nothing could be read or indexed
    files_indexed: int


class DeleteResponse(BaseModel):
    deleted: str
    files: list[str]
