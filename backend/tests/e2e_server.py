"""The real API with stand-in models, for the browser tests: no keys, no network, same answers every run.

    python tests/e2e_server.py 8020
"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.update(
    NVIDIA_API_KEY="test-key-not-real",
    USERS_ROOT=tempfile.mkdtemp(prefix="pagehound-e2e-"),
    CF_ACCOUNT_ID="",
    CF_API_TOKEN="",
    DEMO_MODE="false",
    SERPER_API_KEY="",
    LANGCHAIN_API_KEY="",
    CORS_ORIGINS=os.environ.get("CORS_ORIGINS", "http://localhost:3020"),
)

import graph.workflow as workflow  # noqa: E402
from tests.fakes import CitingModel, WordEmbeddings  # noqa: E402

workflow.ChatNVIDIA = lambda **kwargs: CitingModel(responses=["unused"])
workflow.make_embeddings = lambda api_key: WordEmbeddings()

if __name__ == "__main__":
    import uvicorn

    from api.main import app

    uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]) if len(sys.argv) > 1 else 8020, log_level="warning")
