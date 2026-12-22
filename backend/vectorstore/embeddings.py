"""The embedding client: Cloudflare Workers AI when its credentials are set, otherwise NVIDIA NIM."""
from __future__ import annotations

import requests
from langchain_core.embeddings import Embeddings
from langchain_nvidia_ai_endpoints import NVIDIAEmbeddings

import config


class CloudflareEmbeddings(Embeddings):
    def __init__(self, account_id: str, api_token: str, model: str, timeout: float = 60):
        self._url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"
        self._headers = {"Authorization": f"Bearer {api_token}"}
        self._timeout = timeout

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), config.EMBED_BATCH_SIZE):
            batch = texts[start: start + config.EMBED_BATCH_SIZE]
            response = requests.post(self._url, headers=self._headers, json={"text": batch}, timeout=self._timeout)
            if not response.ok:
                # Cloudflare's reason (bad token, daily free limit reached) is in the body, not the status line.
                raise RuntimeError(f"Cloudflare embeddings failed ({response.status_code}): {response.text[:200]}")
            data = response.json()["result"]["data"]
            if len(data) != len(batch):
                raise RuntimeError(f"Cloudflare returned {len(data)} vectors for {len(batch)} texts")
            vectors.extend(data)
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


def make_embeddings(nvidia_api_key: str) -> Embeddings:
    if config.USE_CLOUDFLARE_EMBEDDINGS:
        return CloudflareEmbeddings(config.CF_ACCOUNT_ID, config.CF_API_TOKEN, config.EMBEDDING_MODEL)
    return NVIDIAEmbeddings(
        model=config.EMBEDDING_MODEL,
        api_key=nvidia_api_key,
        base_url=config.NVIDIA_BASE_URL,
        truncate="END",
        max_batch_size=config.EMBED_BATCH_SIZE,
    )
