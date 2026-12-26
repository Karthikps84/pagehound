<div align="center">

# 🐾 PageHound

### Ask your documents anything. Get an answer with the page it came from.

Self-hosted, multi-agent RAG: **LangGraph** agents, hybrid search, streamed answers with citations,
a private space for every visitor, no sign-up. **FastAPI** + **Next.js**, running on free **NVIDIA NIM** models.

[![CI](https://github.com/Karthikps84/pagehound/actions/workflows/ci.yml/badge.svg)](https://github.com/Karthikps84/pagehound/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-multi--agent-1C3C3C)
![NVIDIA NIM](https://img.shields.io/badge/NVIDIA-NIM-76B900?logo=nvidia&logoColor=white)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[Quick start](#-quick-start) · [How it works](#-how-it-works) · [Deploy](docs/DEPLOY.md) · [Architecture](docs/ARCHITECTURE.md) · [Contributing](CONTRIBUTING.md)

</div>

<p align="center"><img src="docs/demo.gif" alt="Opening PageHound, loading the sample file with one click, and getting a streamed answer with source citations" width="800"></p>

## 🏗️ How it works

<p align="center">
  <a href="docs/how-it-works.svg">
    <img src="docs/how-it-works.svg" alt="Animated subway map of PageHound. Five routes: uploading a file, asking a question, asking a multi-step question, asking about a picture, and what happens when the documents have no answer. Uploaded files and their index sit inside a private space per browser." width="100%">
  </a>
</p>

| | When you... | The code that runs |
|:-:|---|---|
| 🟢 | **upload a file** | `api` → `loaders` → `vectorstore` (split, embed, index into your private space) |
| 🟣 | **ask a question** | `api` → `router` → `retriever` → `qa` → `verifier` |
| 🧮 | **ask a spreadsheet for a total** | `api` → `tabular` (the model picks the calculation, pandas runs it over every row) |
| 📖 | **summarize or compare** | `api` → `router` → `summarizer` / `comparison` → `longdoc` (reads long files whole) |
| 🟡 | **ask something big** | `api` → `router` → `planner` → `supervisor` → specialist agents → `verifier` |
| 🩷 | **attach a picture** | `api` → `image` (vision model) or `vision_analysis` (YOLO) |
| 🔵 | **ask what your files don't know** | self-hosted: `retriever` → `web_search` → `qa` (needs `SERPER_API_KEY`). Public demo: *"I couldn't find that in your document."* |

<details>
<summary><b>🔬 Zoom in: every module and how they connect</b></summary>

<br>

An arrow means "uses". `config.py` and `utils/logger.py` are used almost everywhere and are left out to keep it readable.

```mermaid
flowchart TB
    subgraph entry["🚪 Ways in"]
        direction LR
        web["frontend/<br/>Next.js chat UI"]
        st["app.py<br/>Streamlit UI"]
        cli["main.py<br/>CLI"]
        ev["eval/<br/>quality checks"]
    end

    subgraph http["🔐 api/"]
        direction LR
        main["main.py<br/>endpoints"]
        auth["auth.py<br/>private visitor spaces"]
        sess["sessions.py<br/>chat sessions"]
        sys["systems.py<br/>one system per visitor"]
        demo["demo.py<br/>limits, 24h cleanup"]
        sch["schemas.py<br/>request models"]
    end

    subgraph core["🧭 graph/"]
        direction LR
        wf["workflow.py<br/>LangGraph pipeline"]
        state["state.py<br/>shared state"]
    end

    subgraph think["🧠 agents/ · deciding"]
        direction LR
        router["router"]
        planner["planner"]
        sup["supervisor"]
        mem["memory"]
    end

    subgraph work["🛠️ agents/ · doing"]
        direction LR
        qa["qa"]
        summ["summarizer"]
        comp["comparison"]
        table["table"]
        tab["tabular"]
        long["longdoc"]
        code["coding"]
        img["image"]
        yolo["vision_analysis"]
    end

    subgraph check["✅ agents/ · checking"]
        direction LR
        ver["verifier"]
        ref["reflection"]
    end

    subgraph know["📚 Your documents"]
        direction LR
        ra["agents/retrieval"]
        ret["retriever/<br/>dense + BM25 + rerank"]
        vs["vectorstore/<br/>Chroma, incremental index"]
        load["loaders/<br/>PDF, Office, CSV, images"]
    end

    subgraph support["🧰 Support"]
        direction LR
        orch["orchestration/<br/>model router, cache, timings"]
        prompts["prompts/"]
        search["utils/web_search"]
        up["utils/uploads<br/>safe file access"]
    end

    subgraph ext["☁️ Outside"]
        direction LR
        nim["NVIDIA NIM"]
        serper["Serper"]
        ul["Ultralytics YOLO"]
    end

    web -->|HTTP + SSE| main
    st --> wf
    cli --> wf
    ev --> wf

    main --> auth
    main --> sess
    main --> sys
    main --> demo
    demo --> sys
    main --> sch
    main --> up
    sess --> mem
    sys --> wf

    wf --> state
    wf --> router
    wf --> planner
    wf --> sup
    wf --> mem
    wf --> qa & summ & comp & table & code & img & yolo
    wf --> tab
    summ & comp --> long
    wf --> ver
    wf --> ref
    wf --> ra
    wf --> vs
    wf --> orch
    wf --> search

    planner --> state
    sup --> state

    summ & comp & table --> ra
    ra --> ret
    ra --> vs
    vs --> load

    qa & summ & comp & table --> orch
    router & planner & qa & summ & comp & table & code & img & ver & ref --> prompts
    img --> up
    yolo --> up

    wf -.-> nim
    search -.-> serper
    yolo -.-> ul
```

</details>

Design decisions and known limits are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## 🔐 No sign-up, and your files stay yours

```mermaid
flowchart LR
    open(["🌐 Open the page"]) --> space["🔒 You get your own<br/>private space"]
    space --> up["📄 Upload a document"]
    space --> sample["✨ or try the sample file"]
    up --> ask["💬 Ask about it"]
    sample --> ask
    ask --> found{"Is the answer<br/>in your files?"}
    found -->|yes| cite["✅ Answer, with the<br/>page it came from"]
    found -->|"no, on your laptop"| web["🔎 Web search<br/>(if you added a Serper key)"]
    found -->|"no, on a public demo"| nope["🤷 I couldn't find that<br/>in your document"]
```

There are no accounts. Your browser gets its own folder and its own search index, and no other visitor can read either.
One setting, `DEMO_MODE`, decides how it behaves:

| | On your laptop (default) | On a public site (`DEMO_MODE=true`) |
|---|---|---|
| Files per visitor | no limit | 5 |
| Questions per visitor | no limit | 30, and 500 a day for the whole site |
| Files are deleted | when you delete them | automatically, after 24 hours |
| The answer isn't in your files | web search, if you set `SERPER_API_KEY` | it says so. Web search is off |

Either way, documents and questions are processed by NVIDIA NIM, and by Cloudflare Workers AI for embeddings if you configure it.

## ⚡ Quick start

You need Docker and a free key from [build.nvidia.com](https://build.nvidia.com).

```bash
git clone https://github.com/Karthikps84/pagehound.git
cd pagehound
cp .env.example .env      # put your NVIDIA_API_KEY in .env
docker compose up --build
```

Open **http://localhost:3000**, drop in a file and ask about it. No sign-up. No file handy? Click *try it with a sample file*.

> **Putting it on the internet?** Set `DEMO_MODE=true` first, or anyone with the link can use your NVIDIA key without limits.
> See the [deploy guide](docs/DEPLOY.md).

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
- 📌 **Shows its source**: answers carry `[file p.X]` citations. Click one to see that PDF page with the passage highlighted
- 🤝 **Works with your agent**: an [MCP server](#-let-an-agent-search-your-library) lets Claude and other agents search your library
- ➗ **Calculates over the whole spreadsheet**: totals, averages, medians, minimums, maximums and counts in CSV and Excel files, with filters and grouping. The arithmetic is done by pandas on every row, not by the model, and no model-written code is run
- 📖 **Reads long documents whole**: summaries and comparisons work through the file in order, not just the first few passages (up to about 600 pages per file; past that, the answer says so)
- ✅ **Checks its answers**: each answer from your documents gets a confidence score, a weak one can be rewritten against its sources, and one that still scores low is shown with a warning
- 🚩 **Says when a file can't be read**: a corrupt file is reported at upload instead of being listed as indexed
- ⚡ **Streams**: words appear as the model writes them
- 🧮 **Does more than Q&A**: summaries, document comparison, table extraction, code, and object detection on images
- 🔐 **Private without an account**: every browser gets its own documents and its own index, with nothing to sign up for
- ♻️ **Indexes incrementally**: add a file and only that file is embedded; a failed embedding call is retried later

## 🛠️ Built like a product

| | |
|---|---|
| **Tests** | 170+ unit and API tests with no API keys, including regression tests for cross-visitor file access, and Playwright tests that drive the real app on a desktop and a phone screen |
| **Quality gate** | 30 questions against a reference corpus, run on the real models; CI fails below 80% |
| **CI/CD** | Lint, tests and build on every PR, CodeQL, Dependabot, semantic versioning with release-please, Docker images on GHCR |
| **Security** | per-visitor isolation with signed tokens, rate limiting, upload limits, a demo mode with usage caps and automatic deletion, no internal errors in API responses |
| **Operations** | One-command Docker Compose, non-root containers, health checks, request IDs in logs |

## 🔌 API

Interactive docs are at `http://localhost:8000/docs`. Everything except `/health` and `/auth/guest` needs an `Authorization: Bearer <token>` header, with the token from `/auth/guest`.

| Endpoint | Purpose |
|---|---|
| `POST /auth/guest` | A new, empty, private space. Returns its token |
| `GET /space`, `POST /sample` | Limits for this space / add the sample file to it |
| `POST /ask/stream` | Server-sent events: `meta`, many `token`, then `done` with the full answer |
| `POST /ask` | The same answer in one response |
| `GET /files`, `POST /upload`, `DELETE /files/{name}` | Your documents |
| `GET /files/{name}/content` | Download one of your files |
| `POST /search` | The passages that best match a query, without a written answer |
| `POST /ask/image`, `POST /ask/vision-analysis` | Ask about an image / detect objects in it |

## 🤝 Let an agent search your library

The MCP server gives an agent two read-only tools, `list_documents` and `search_documents`. It talks to your running PageHound as you, so it sees your files and nobody else's.

1. Open the web app, and in the browser console run `localStorage.getItem("pagehound_token")`.
2. Add the server to your agent. For Claude Code, from the repository folder:

```bash
claude mcp add pagehound -e PAGEHOUND_TOKEN=paste-your-token -e PAGEHOUND_URL=http://localhost:8000 -- uv run --directory "$PWD/backend" python mcp_server.py
```

The token opens your files, so treat it like a password. On a public demo each search counts as one question.

## ⚙️ Configuration

Deployment settings are environment variables, documented in [.env.example](.env.example):

| Variable | Default | |
|---|---|---|
| `NVIDIA_API_KEY` | required | LLM, vision and (unless Cloudflare is set) embedding models |
| `CF_ACCOUNT_ID`, `CF_API_TOKEN` | empty | Use Cloudflare Workers AI (`bge-m3`) for embeddings |
| `AUTH_SECRET` | generated | Signs visitor tokens. Set it on a server |
| `DEMO_MODE` | `false` | Turn on for a public site: 5 files and 30 questions per visitor, files deleted after 24 hours, no web search fallback |
| `CORS_ORIGINS` | `http://localhost:3000` | Web origins allowed to call the API |
| `MAX_UPLOAD_MB` | `50` | Per-file upload limit |
| `SERPER_API_KEY` | off | Enables web-search fallback. Never used when `DEMO_MODE=true` |

Models and retrieval knobs live in [backend/config.py](backend/config.py).

## 🧪 Development

```bash
make check   # lint + tests + frontend build, same as CI
make e2e     # browser tests with stand-in models (once: cd frontend && npx playwright install chromium)
make eval    # answer-quality check against the real models

make eval-long   # summaries, comparisons and facts across two long documents (downloads them first)
```

See [CONTRIBUTING.md](CONTRIBUTING.md). Security reports go through [SECURITY.md](SECURITY.md).

## 🗺️ Roadmap

- [ ] Persistent chat history
- [ ] Fully offline mode with Ollama

## 📄 License

[MIT](LICENSE). If PageHound is useful to you, a ⭐ helps other people find it.
