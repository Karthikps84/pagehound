# Architecture

<p align="center"><img src="how-it-works.svg" alt="Animated subway map of how a request travels through PageHound" width="100%"></p>

## Layout

| Path | Responsibility |
|---|---|
| `backend/api/` | HTTP layer: visitor spaces, request validation, SSE streaming, demo limits. No model logic. |
| `backend/graph/` | LangGraph workflow: analyze, plan, execute, finalize. |
| `backend/agents/` | One class per specialist (QA, summarizer, comparison, table, code, image, verifier, ...). |
| `backend/retriever/` | Dense + BM25 search, reciprocal rank fusion, MMR. |
| `backend/vectorstore/` | Chroma index and the incremental indexing manifest. |
| `backend/loaders/` | File formats to documents. |
| `backend/orchestration/` | Model routing, caches, timing. |
| `backend/eval/` | Answer-quality gate and heavier evaluation scripts. |
| `frontend/` | Next.js chat UI. Talks to the backend only over HTTP. |

## Life of a question

1. `POST /ask/stream` authenticates the token and loads that user's system and conversation memory.
2. The router picks a route. Plain document questions stream directly; tables, images, detection and
   multi-part questions go through the full graph.
3. Retrieval runs dense and BM25 search, fuses the two rankings, re-ranks and diversifies the result.
4. The specialist agent answers from those chunks, with `[file p.X]` citations.
5. The verifier scores grounding; a low score triggers one revision.

## Decisions worth knowing

- **One index per user.** Isolation comes from separate directories, not from a metadata filter that a
  forgotten `where` clause could skip.
- **File names from models and clients are untrusted.** Anything that opens a file by name goes through
  `utils.uploads.resolve_data_file`.
- **Indexing is incremental and self-healing.** A manifest records size and mtime per file. A file is recorded
  only after all its chunks are stored, so a rate-limited embedding call is retried next time. Changing
  `EMBEDDING_MODEL` rebuilds the index.
- **Only the first turn of a conversation is cached.** A follow-up like "explain more" means different things
  in different conversations.
- **Web search is optional.** Without `SERPER_API_KEY`, or if Serper is down, answers come from documents only.

## Known limits

- Sessions, rate limits and caches live in process memory: run one API replica, or move them to Redis first.
- Visitor spaces are folders under `USERS_ROOT`: mount it on persistent storage and back it up if you self-host.
- A space belongs to a browser. Clearing its storage, or switching devices, gives a new empty space.
- Chroma runs embedded. A large multi-tenant deployment would want a vector database server.
