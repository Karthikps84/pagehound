# Changelog

## [3.0.1](https://github.com/Karthikps84/pagehound/compare/v3.0.0...v3.0.1) (2026-12-22)


### Bug Fixes

* calculate spreadsheet totals and extremes over every row ([21a31bd](https://github.com/Karthikps84/pagehound/commit/21a31bd5d4757198787554af8f040af4334bf548))
* correct spreadsheet totals, forget deleted content, report unreadable files ([741ca0b](https://github.com/Karthikps84/pagehound/commit/741ca0bcf4e6af1ba56e965484c12cfe91359cbe))
* report unreadable uploads, forget deleted content, reject bad questions ([7708af8](https://github.com/Karthikps84/pagehound/commit/7708af8e7673e470ccdafb81ab1c596b457b3db6))

## [3.0.0](https://github.com/Karthikps84/pagehound/compare/v2.1.1...v3.0.0) (2026-12-22)


### ⚠ BREAKING CHANGES

* /auth/register, /auth/login, /auth/me and ALLOW_SIGNUP are removed. Get a token from POST /auth/guest. Documents uploaded under old accounts stay on disk in USERS_ROOT but are no longer shown in the app.

### Features

* eval harness for long real documents ([c9fee73](https://github.com/Karthikps84/pagehound/commit/c9fee7302ae5b61abcbdf3dd4742291daacda816))
* optional Cloudflare Workers AI embeddings (bge-m3) ([631c0b0](https://github.com/Karthikps84/pagehound/commit/631c0b04e3f86600f56ab26ba9721d6f0adcb0ef))
* question set for the long-document eval and pinned document hashes ([c4b1f13](https://github.com/Karthikps84/pagehound/commit/c4b1f1359406f7875b4e980e87d284b6a237bac4))
* replace accounts with a private space per visitor ([7950eb1](https://github.com/Karthikps84/pagehound/commit/7950eb13de6fc9e5179bb413c187b0195237c75e))
* revise or flag low-scoring streamed answers ([70b590c](https://github.com/Karthikps84/pagehound/commit/70b590ca7a310f505a6182fe07b98e988fa65a3c))
* turn off the web search fallback in demo mode ([e277b35](https://github.com/Karthikps84/pagehound/commit/e277b350cea46871449bd4663dd7a3532b9f37ba))
* whole-file summaries, checked answers, long-document eval, Cloudflare embeddings ([a12f44e](https://github.com/Karthikps84/pagehound/commit/a12f44e9328c43933c48f5787fe44171e1bfdeac))


### Bug Fixes

* summaries and comparisons now read the whole file ([5953c46](https://github.com/Karthikps84/pagehound/commit/5953c46eb1cac01ad53c481d4afac155f4d6db11))
* use poolside/laguna-xs-2.1 for the text models ([880dfb0](https://github.com/Karthikps84/pagehound/commit/880dfb0a1473d2d577b65fa0c2fa9a6de4fe6229))


### Documentation

* correct out-of-date model comments in config ([c671881](https://github.com/Karthikps84/pagehound/commit/c671881a60f9947eb3bd0910031816a06036229d))
* update README, diagrams and guides for private spaces and demo … ([86f9f95](https://github.com/Karthikps84/pagehound/commit/86f9f958dc82d2a38f5206466370c309feb89902))
* update README, diagrams and guides for private spaces and demo mode ([2ea598f](https://github.com/Karthikps84/pagehound/commit/2ea598f6d9048a235c8b407e30b286c1814047b4))

## [2.1.1](https://github.com/Karthikps84/pagehound/compare/v2.1.0...v2.1.1) (2026-12-16)


### Bug Fixes

* index uploaded Excel files ([180b743](https://github.com/Karthikps84/pagehound/commit/180b743c0150e0abc56a5a8ab095703e0d8c15b2))

## [2.1.0](https://github.com/Karthikps84/pagehound/compare/v2.0.0...v2.1.0) (2026-12-16)


### Features

* harden the API and chat UI for production ([6304336](https://github.com/Karthikps84/pagehound/commit/6304336b42422c254e864a197018dd4711bbb3fc))
* PageHound, production-ready release ([b369549](https://github.com/Karthikps84/pagehound/commit/b369549f92cee4d5802c64ec91a937f5fdf3e91a))
* rebrand as PageHound with Docker, CI and project docs ([83fcd37](https://github.com/Karthikps84/pagehound/commit/83fcd373a2eae47be328cb8a209e7855a1b9a1db))


### Bug Fixes

* close cross-user file read and fix routing, caching and indexing bugs ([962f042](https://github.com/Karthikps84/pagehound/commit/962f042bdefea289a1b41bd06aef2a650ba15a9d))

## [2.0.0](https://github.com/Karthikps84/nexus_ai_multi-agent_rag/compare/v0.1.1...v2.0.0) (2026-11-01)


### ⚠ BREAKING CHANGES

* every endpoint except /health and /auth/* now requires a bearer token.

### Features

* per-user accounts, streaming answers and document deletion in the API ([f97bbc7](https://github.com/Karthikps84/nexus_ai_multi-agent_rag/commit/f97bbc7ca3304c2a5fe730787e9fe7d4f145be30))
* sign-in screen, streamed answers and delete button in the UI ([51cf7ed](https://github.com/Karthikps84/nexus_ai_multi-agent_rag/commit/51cf7ede94c334c81d69c3ee76334a9848bbe641))


### Bug Fixes

* avoid exposing internal errors in stream SSE response ([8aa78cc](https://github.com/Karthikps84/nexus_ai_multi-agent_rag/commit/8aa78ccda2d6c09628414b0e1acfc02544870e43))
* stop routing 'Docker images' to the image agent and splitting simple 'and' questions ([1f5aee6](https://github.com/Karthikps84/nexus_ai_multi-agent_rag/commit/1f5aee63752effd381c56474dce80842025503ba))


### Documentation

* add docker compose, deployment guide and README updates for v2 ([e25c4ad](https://github.com/Karthikps84/nexus_ai_multi-agent_rag/commit/e25c4adc8576a01d376c39240adbaf3bca735e88))

## [0.1.1](https://github.com/Karthikps84/nexus_ai_multi-agent_rag/compare/v0.1.0...v0.1.1) (2026-10-29)


### Documentation

* add project description ([446adc4](https://github.com/Karthikps84/nexus_ai_multi-agent_rag/commit/446adc4033cbf09c04c3791406f342438f2cb059))
* add project description ([e79eb87](https://github.com/Karthikps84/nexus_ai_multi-agent_rag/commit/e79eb8725c6d837ab48eb8afd3e55e6048c835c9))
