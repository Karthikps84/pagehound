# Contributing

Thanks for helping. Small, focused pull requests are the easiest to review.

## Setup

You need Python 3.12+, Node 22, and [uv](https://docs.astral.sh/uv/).

```bash
cp .env.example .env   # add your NVIDIA_API_KEY
make setup
make api               # terminal 1
make web               # terminal 2
```

The app runs without limits by default. To work on the public-demo behaviour (limits, auto-deletion, the privacy
notice), start the API with `DEMO_MODE=true make api`.

## Before you open a PR

- `make check` runs lint, tests and the frontend build, the same things CI runs. Tests need no API keys.
- A bug fix comes with a test that fails without it.
- If you touched the web app, run `make e2e`.
- If you touched prompts, models or retrieval, run `make eval`.
- Give the PR a [Conventional Commit](https://www.conventionalcommits.org) title (`feat: ...`, `fix: ...`, `docs: ...`).
  release-please builds the changelog and the next version number from these.

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) explains where things live.
