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
| `backend/mcp_server.py` | Read-only MCP tools for agents. A client of the HTTP API, so it has no access of its own. |
| `frontend/` | Next.js chat UI. Talks to the backend only over HTTP. |

## Life of a space

There are no accounts. A *space* is one folder under `USERS_ROOT`, holding one browser's documents and index.

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as API
    participant S as users/guest-xxxx/
    B->>A: POST /auth/guest (first visit)
    A->>S: create an empty folder
    A-->>B: signed token, kept in localStorage
    B->>A: POST /upload or POST /sample + token
    A->>S: save the file in data/, index it in storage/
    B->>A: POST /ask/stream + token
    A->>S: search this folder's index only
    A-->>B: streamed answer with citations
    Note over A,S: DEMO_MODE=true: every 10 minutes, guest folders<br/>older than DEMO_TTL_HOURS are deleted
    B->>A: next request with the old token
    A-->>B: 401, so the web app asks for a new space
```

## Life of a question

1. `POST /ask/stream` checks the token and loads that visitor's system and conversation memory. In demo mode it
   also counts the question against the visitor's limit and the site's daily limit.
2. The router picks a route. Plain document questions stream directly; tables, images, detection and
   multi-part questions go through the full graph.
3. Retrieval runs dense and BM25 search, fuses the two rankings, re-ranks and diversifies the result.
4. If a passage is relevant enough, the specialist agent answers from those chunks, with `[file p.X]` citations.
   If none is, the answer comes from web search, or in demo mode is "I couldn't find that in your document."
5. The verifier scores grounding; a low score triggers one revision.

## Decisions worth knowing

- **One index per visitor.** Isolation comes from separate directories, not from a metadata filter that a
  forgotten `where` clause could skip.
- **No accounts.** People trying a document tool should not have to register first. A signed token naming a
  random folder gives the same isolation without storing names or passwords.
- **Cleanup can only delete guest folders.** It runs only in demo mode, only matches `guest-*` directly under
  `USERS_ROOT`, and skips symlinks.
- **File names from models and clients are untrusted.** Anything that opens a file by name goes through
  `utils.uploads.resolve_data_file`.
- **Indexing is incremental and self-healing.** A manifest records size and mtime per file. A file is recorded
  only after all its chunks are stored, so a rate-limited embedding call is retried next time. Changing
  `EMBEDDING_MODEL` rebuilds the index.
- **Citations open the real page.** The viewer fetches the file with the visitor's token, draws the cited page
  with PDF.js and highlights the text that appears in the retrieved passage. PDF pages are numbered from 1.
- **Document text is data.** Prompts keep the rules in a system message and the files between `<documents>`
  tags. This lowers the risk from text written to steer the model; it cannot remove it.
- **A busy model is retried.** 429 and 502-504 from NVIDIA are tried again three times, then reported as busy.
- **Only the first turn of a conversation is cached.** A follow-up like "explain more" means different things
  in different conversations.
- **Web search is optional, and never on in demo mode.** Visitors are told their data goes to NVIDIA, so their
  questions must not go to a search engine. The check is in `utils.web_search` itself, as well as in the workflow.

## Known limits

- Sessions, rate limits and caches live in process memory: run one API replica, or move them to Redis first.
- Visitor spaces are folders under `USERS_ROOT`: mount it on persistent storage and back it up if you self-host.
- A space belongs to a browser. Clearing its storage, or switching devices, gives a new empty space.
- Demo limits are per space, so clearing storage resets them. The site-wide daily limit is what caps cost, and
  that counter is in memory: a restart resets it.
- New spaces are limited to 30 a minute per client IP. Behind a proxy that hides client IPs, all visitors share that.
- The highlight needs a text layer: a scanned page opens without one. Office and text files show the passage itself.
- Upgrading from 3.0 rebuilds each index once, on first use, which re-embeds the files.
- Chroma runs embedded. A large multi-tenant deployment would want a vector database server.
