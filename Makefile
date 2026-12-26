.PHONY: setup api web test e2e lint check eval eval-long docker

setup: ## install backend and frontend dependencies
	cd backend && uv sync --group dev
	cd frontend && npm ci

api: ## run the API on :8000
	cd backend && uv run uvicorn api.main:app --reload

web: ## run the chat UI on :3000
	cd frontend && npm run dev

test:
	cd backend && uv run pytest -q

e2e: ## browser tests with stand-in models (once: cd frontend && npx playwright install chromium)
	cd frontend && npx playwright test

lint:
	cd backend && uv run ruff check .
	cd frontend && npm run lint

check: lint test ## everything CI runs
	cd frontend && npm run build

eval: ## answer-quality check against the real models (needs NVIDIA_API_KEY)
	cd backend && uv run python eval/ci_eval.py --min-score 0.8
eval-long: ## summaries, comparisons and facts across long real documents (downloads them first)
	cd backend && uv run python eval/fetch_long_docs.py && uv run python eval/long_eval.py $(if $(wildcard backend/eval/long_eval_baseline.json),--baseline eval/long_eval_baseline.json)

docker: ## run the whole app in containers
	docker compose up --build
