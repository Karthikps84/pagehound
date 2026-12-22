import os
from pathlib import Path

DATA_DIR = Path("data")
STORAGE_DIR = Path("storage")

# Each visitor's library lives under USERS_ROOT/<space_id>/{data,storage}; the space
# token signing secret lives there too. Never commit this folder.
USERS_ROOT = Path(os.getenv("USERS_ROOT", "users"))
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "50"))
MAX_ACTIVE_USER_SYSTEMS = int(os.getenv("MAX_ACTIVE_USER_SYSTEMS", "6"))

# Turn on for a public demo: caps what each visitor can do and deletes their files after DEMO_TTL_HOURS.
DEMO_MODE = os.getenv("DEMO_MODE", "false").strip().lower() == "true"
DEMO_TTL_HOURS = int(os.getenv("DEMO_TTL_HOURS", "24"))
DEMO_MAX_FILES = int(os.getenv("DEMO_MAX_FILES", "5"))
DEMO_MAX_QUESTIONS = int(os.getenv("DEMO_MAX_QUESTIONS", "30"))
DEMO_MAX_QUESTIONS_TOTAL = int(os.getenv("DEMO_MAX_QUESTIONS_TOTAL", "500"))

# pyrefly: ignore[missing-import]
from dotenv import load_dotenv
load_dotenv()

# The chat and vision model IDs below answered a live call on 2026-12-22. NVIDIA retires or
# degrades NIM models with no warning on the free tier (the earlier defaults,
# meta/llama-3.1-*, nvidia/nemotron-nano-12b-v2-vl and nvidia/nv-embedqa-e5-v5, returned
# HTTP 410 Gone in Aug 2026; on 2026-12-21 the Nemotron embedding models, bolt-e4b and
# minimax-m3.1-flash stopped answering), so re-check
# https://integrate.api.nvidia.com/v1/models if calls start failing.
#
# Most chat models in the catalog are "reasoning" models: they spend tokens on a hidden
# reasoning field and return a SHORT OR EMPTY answer (qwen4, inkling-2, nemotron-3.5
# lightning and nemotron-3 nano all did on a 3,500-character question, a routing prompt
# and a note-taking prompt). poolside/laguna-xs-2.1 is the one that answered all three
# in full (2-13s), so it is used for both text tiers.
NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"

# Every model (LLM, vision, embedding) is served by NVIDIA NIM with
# NVIDIA_API_KEY, except embeddings when Cloudflare is configured (see EMBEDDING_MODEL).
#
# FAST_LLM_MODEL serves nearly every route, including checking answers; LLM_MODEL is the
# "primary" tier, used only for "code" tasks (see MODEL_ROUTING below). They can be
# different models; today the same one is the only reliable choice.
FAST_LLM_MODEL = "poolside/laguna-xs-2.1"
LLM_MODEL = "poolside/laguna-xs-2.1"
# Chosen after z-ai/glm-5.3-flash timed out (>100s) on every call; this one answered an
# image question in 1.4s in Oct 2026 and a one-word call in 1.0s on 2026-12-22.
VISION_MODEL = "nvidia/nemotron-3.5-super-vl-120b-a12b"
# Changing this model needs a full re-index (storage/ and users/*/storage/), even at the
# same dimension: vectors from different models are not comparable.
# Embeddings come from Cloudflare Workers AI (free daily allowance) when both values below are set,
# otherwise from NVIDIA. Switching provider re-indexes every library on its next load.
CF_ACCOUNT_ID = os.getenv("CF_ACCOUNT_ID", "")
CF_API_TOKEN = os.getenv("CF_API_TOKEN", "")
USE_CLOUDFLARE_EMBEDDINGS = bool(CF_ACCOUNT_ID and CF_API_TOKEN)
EMBEDDING_MODEL = "@cf/baai/bge-m3" if USE_CLOUDFLARE_EMBEDDINGS else "nvidia/nemotron-3.5-embed-1b"

# Several NVIDIA NIM models are "reasoning" models that spend tokens on a
# hidden reasoning_content field before (or instead of) the visible answer.
# Without a generous token budget, they hit finish_reason="length" and
# return an EMPTY content string -- confirmed live, twice, with two
# different models during this project's setup. This budget covers typical
# reasoning overhead (can run 1000+ tokens) plus a real answer.
LLM_MAX_TOKENS = 4096


CHUNK_SIZE = 900
CHUNK_OVERLAP = 150
EMBED_BATCH_SIZE = 48
EMBED_WORKERS = 5

SIMILARITY_TOP_K = 10
FINAL_TOP_K = 6
# Measured on the CI reference corpus: questions answered by the docs score
# 0.185-0.529, unrelated questions 0.023-0.055. 0.30 sat inside the in-doc
# range and wrongly sent answerable questions to web search.
# Best-chunk similarity below this means "not in your documents". The scale depends on the embedding model.
# With bge-m3, real questions scored 0.40-0.74 and unrelated ones 0.31-0.49: they overlap, so the cut-off
# is kept low and an off-topic question that passes it is left to the model to decline.
SIMILARITY_THRESHOLD = 0.35 if USE_CLOUDFLARE_EMBEDDINGS else 0.12
# A question this similar to an earlier one gets the cached answer. bge-m3 scores "default port for http?"
# against "...for https?" at 0.933, so it needs a stricter cut-off.
SEMANTIC_CACHE_THRESHOLD = 0.97 if USE_CLOUDFLARE_EMBEDDINGS else 0.93
USE_MMR = True
ENABLE_HYBRID_SEARCH = True
ENABLE_RERANK = True
RETRIEVAL_CONTEXT_CHAR_BUDGET = 12000

WEB_SEARCH_RESULTS = 3

ENABLE_DOCLING_OCR = False   # heavy neural OCR fallback; off by default (see loaders module)
CAPTION_IMAGES = False       # set True to caption extracted images with VISION_MODEL (adds latency/cost)

# --- NVIDIA transport resilience ---
NVIDIA_PRIMARY_TIMEOUT_SECONDS = 180
NVIDIA_FAST_TIMEOUT_SECONDS = 90
NVIDIA_VISION_TIMEOUT_SECONDS = 90
NVIDIA_REQUEST_RETRIES = 2
NVIDIA_RETRY_BACKOFF_SECONDS = 2.0

MAX_HISTORY_TURNS = 6
TABLE_MAX_CHUNKS_PER_FILE = 6  # table extraction still reads only this many chunks per file

# Summaries and comparisons read the whole file (agents/longdoc.py). A file that fits its share of the budget is
# read as is; a longer one is read window by window and condensed to notes first. Characters, about 4 per token.
SUMMARY_CONTEXT_CHARS = 40000
COMPARE_CONTEXT_CHARS = 40000
LONGDOC_WINDOW_CHARS = 30000   # how much of a long file one note-taking call reads
LONGDOC_MAX_WINDOWS = 40       # about 600 pages; a longer file is read up to here and the answer says so
LONGDOC_WORKERS = 4            # note-taking calls in flight at once
ENABLE_QUERY_REWRITE = True
QUERY_REWRITE_MAX_QUESTION_CHARS = 120
QUERY_REWRITE_TRIGGER_TERMS = (
    "it", "they", "them", "that", "those", "this", "these", "former", "latter",
    "second one", "first one", "above", "previous", "earlier",
)

# --- Verification ---
VERIFY_ANSWERS = True           # run the Citation & Verification agent after generation
VERIFY_MIN_OVERLAP = 0.15       # below this lexical-overlap ratio, a sentence is flagged unsupported
SUPERVISOR_MIN_CONFIDENCE = 0.35
FINAL_VERIFICATION_CONFIDENCE_THRESHOLD = 0.55
FINAL_VERIFICATION_FORCE_LLM_THRESHOLD = 0.35
ENABLE_REFLECTION = True
REFLECTION_MIN_ANSWER_CHARS = 240
REFLECTION_TRIGGER_CONFIDENCE = 0.55
REFLECTION_ROUTES = {"local"}

# --- Observability ---
LANGSMITH_ENABLED = True
LANGSMITH_PROJECT = "multiagent-rag"

# --- Caching ---
RESPONSE_CACHE_TTL_SECONDS = 1800
RETRIEVAL_CACHE_TTL_SECONDS = 1800
EMBEDDING_CACHE_TTL_SECONDS = 7200
RESPONSE_CACHE_MAX_ENTRIES = 256
RETRIEVAL_CACHE_MAX_ENTRIES = 256
EMBEDDING_CACHE_MAX_ENTRIES = 2048

# --- Model routing ---
MODEL_ROUTING = {
    "default": "fast",
    "retrieve": "fast",
    "qa": "fast",
    "summarize": "fast",
    "compare": "fast",
    "table": "fast",
    "planner": "fast",
    "supervisor": "fast",
    "code": "primary",
    "image": "vision",
    "vision_analysis": "fast",
    "verify": "verifier",
    "reflect": "verifier",
}

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".xls", ".csv", ".pptx", ".txt", ".md"} | IMAGE_EXTENSIONS

# --- Vision Analysis (real CV inference, not a VLM caption) ---
ENABLE_VISION_ANALYSIS = True
# Weights string is passed straight to ultralytics.YOLO(...). If the file
# isn't already present locally, ultralytics downloads it automatically
# from the official ultralytics/assets GitHub Releases on first use --
# no manual download, no API key, no separate service. That IS the
# "get it from the GitHub repo" mechanism; there's no other API/MCP layer
# needed for this.
#
# To move to a newer model as Ultralytics ships one: change ONLY this
# string. Check current options at https://docs.ultralytics.com/models
# before bumping -- model family names change (yolo11 -> yolo26 happened
# Jan 2026), and this string isn't validated at import time.
#
# Scale suffix trades speed for accuracy: n (nano) < s < m < l < x (xlarge).
# 'n' is the right choice for a live demo on CPU; bump to 's' or 'm' only
# if you have GPU inference available, since larger scales get slow on CPU.
VISION_ANALYSIS_WEIGHTS = "yolo26n.pt"
VISION_ANALYSIS_CONFIDENCE = 0.25
VISION_ANALYSIS_MAX_DETECTIONS = 50
