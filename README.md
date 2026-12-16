<div align="center">

# 🐾 PageHound

### Ask your documents anything. Get an answer with the page it came from.

Self-hosted, multi-agent RAG: **LangGraph** agents, hybrid search, streamed answers with citations,
private per-user libraries. **FastAPI** + **Next.js**, running on free **NVIDIA NIM** models.

[![CI](https://github.com/Karthikps84/nexus_ai_multi-agent_rag/actions/workflows/ci.yml/badge.svg)](https://github.com/Karthikps84/nexus_ai_multi-agent_rag/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-multi--agent-1C3C3C)
![NVIDIA NIM](https://img.shields.io/badge/NVIDIA-NIM-76B900?logo=nvidia&logoColor=white)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[Quick start](#-quick-start) · [How it works](#-how-it-works) · [Deploy](docs/DEPLOY.md) · [Architecture](docs/ARCHITECTURE.md) · [Contributing](CONTRIBUTING.md)

</div>

<p align="center"><img src="docs/demo.gif" alt="PageHound answering a question with streamed text and source citations" width="800"></p>

## ⚡ Quick start

You need Docker and a free key from [build.nvidia.com](https://build.nvidia.com).

```bash
git clone https://github.com/Karthikps84/nexus_ai_multi-agent_rag.git pagehound
cd pagehound
cp .env.example .env      # put your NVIDIA_API_KEY in .env
docker compose up --build
```

Open **http://localhost:3000**, create an account, drop in a file and ask about it.

<details>
<summary><b>Run it without Docker</b></summary>

You need Python 3.12+, Node 22 and [uv](https://docs.astral.sh/uv/).

```bash
make setup
make api    # terminal 1, http://localhost:8000
make web    # terminal 2, http://localhost:3000
```

There is also the original Streamlit UI (`cd backend && uv run streamlit run app.py`) and a CLI (`cd backend && uv run python main.py`).
</details>

## ✨ What it does

- 📚 **Reads what you have**: PDF, Word, Excel, PowerPoint, CSV, Markdown, text and images
- 🔎 **Finds the right passage**: dense vectors + BM25, rank fusion, re-ranking and MMR, so exact terms *and* meaning both work
- 📌 **Shows its source**: answers carry `[file p.X]` citations
- ⚡ **Streams**: words appear as the model writes them
- 🧮 **Does more than Q&A**: summaries, document comparison, table extraction, code, and object detection on images
- 🔐 **Keeps libraries private**: every user gets their own documents and their own index
- ♻️ **Indexes incrementally**: add a file and only that file is embedded; a failed embedding call is retried later

## 🏗️ How it works

```mermaid
flowchart LR
    U([You]) --> UI[Next.js chat UI]
    UI -->|REST + SSE| API[FastAPI<br/>auth, per-user data]
    API --> G

    subgraph G [LangGraph pipeline]
        direction LR
        A[Analyze<br/>Router] --> P[Plan<br/>Planner] --> E[Execute<br/>Specialist agents] --> F[Finalize<br/>Verify + Reflect]
    end

    E --> R[(Hybrid retrieval<br/>Chroma + BM25 + rerank)]
    E --> V[Vision<br/>YOLO + VLM]
    E -.-> N{{NVIDIA NIM<br/>LLM · Vision · Embeddings}}
    R -.-> N
```

| Agent | Job |
|---|---|
| **Router** | Picks the route: Q&A, summarize, compare, table, code, image or detection |
| **Planner / Supervisor** | Breaks multi-part questions into steps and checks each step's output |
| **Retrieval** | Hybrid search over your library |
| **Specialists** | QA, Summarizer, Comparison, Table, Coding, Image, YOLO vision analysis |
| **Verifier + Reflection** | Scores how well the answer is grounded in the retrieved text and revises low-scoring answers |
| **Memory** | Keeps the conversation, so "explain more about it" works |

More detail, including design decisions and known limits, is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## 🛠️ Built like a product

| | |
|---|---|
| **Tests** | 90+ unit and API tests that run in seconds with no API keys, including regression tests for cross-user file access |
| **Quality gate** | 30 questions against a reference corpus, run on the real models; CI fails below 80% |
| **CI/CD** | Lint, tests and build on every PR, CodeQL, Dependabot, semantic versioning with release-please, Docker images on GHCR |
| **Security** | scrypt password hashing, signed tokens, per-user isolation, login rate limiting, upload limits, no internal errors in API responses |
| **Operations** | One-command Docker Compose, non-root containers, health checks, request IDs in logs |

## 🔌 API

Interactive docs are at `http://localhost:8000/docs`. Everything except `/health` and `/auth/*` needs an `Authorization: Bearer <token>` header from `/auth/login`.

| Endpoint | Purpose |
|---|---|
| `POST /auth/register`, `POST /auth/login`, `GET /auth/me` | Accounts and tokens |
| `POST /ask/stream` | Server-sent events: `meta`, many `token`, then `done` with the full answer |
| `POST /ask` | The same answer in one response |
| `GET /files`, `POST /upload`, `DELETE /files/{name}` | Your documents |
| `POST /ask/image`, `POST /ask/vision-analysis` | Ask about an image / detect objects in it |

## ⚙️ Configuration

Deployment settings are environment variables, documented in [.env.example](.env.example):

| Variable | Default | |
|---|---|---|
| `NVIDIA_API_KEY` | required | LLM, vision and embedding models |
| `AUTH_SECRET` | generated | Signs login tokens. Set it on a server |
| `ALLOW_SIGNUP` | `true` | Set to `false` once your accounts exist |
| `CORS_ORIGINS` | `http://localhost:3000` | Web origins allowed to call the API |
| `MAX_UPLOAD_MB` | `50` | Per-file upload limit |
| `SERPER_API_KEY` | off | Enables web-search fallback |

Models and retrieval knobs live in [backend/config.py](backend/config.py).

## 🧪 Development

```bash
make check   # lint + tests + frontend build, same as CI
make eval    # answer-quality check against the real models
```

See [CONTRIBUTING.md](CONTRIBUTING.md). Security reports go through [SECURITY.md](SECURITY.md).

## 🗺️ Roadmap

- [ ] Click a citation to see the passage highlighted in the PDF
- [ ] Persistent chat history
- [ ] Fully offline mode with Ollama
- [ ] MCP server, so agents like Claude can search your library
- [ ] Playwright end-to-end tests

## 📄 License

[MIT](LICENSE). If PageHound is useful to you, a ⭐ helps other people find it.
