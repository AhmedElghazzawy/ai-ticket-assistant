# Shortcuts for the commands CI runs. `make help` lists them. Every target is a thin wrapper:
# the real commands stay visible here, so nothing is hidden from a reader.
.DEFAULT_GOAL := help
# The package lives in src/helpdesk. It is installed in editable mode, but on macOS the .pth file
# that points there can get the "hidden" flag, which Python 3.12 skips; naming src/ is the fix.
export PYTHONPATH := src
.PHONY: help install db up down serve lint format typecheck test api-drift web-check e2e check api-client context \
	data index eval compare-models

help: ## List the targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

install: ## Install Python and frontend packages exactly as the lockfiles say
	uv sync --locked
	cd frontend && npm ci

db: ## Start only Postgres + pgvector in Docker (what the tests need)
	docker compose up -d --wait db

up: ## Build and run the whole app at http://127.0.0.1:8000
	docker compose up --build

down: ## Stop the containers (the database volume is kept)
	docker compose down

trace: ## Start a local Jaeger for traces at http://127.0.0.1:16686 (then OTEL_ENDPOINT=http://127.0.0.1:4318 make serve)
	docker compose --profile tracing up -d jaeger

serve: ## API with auto-reload at http://127.0.0.1:8000 (frontend dev server: cd frontend && npm run dev)
	uv run uvicorn helpdesk.api.app:create_app --factory --reload


lint: ## ruff lint + format check
	uv run ruff check
	uv run ruff format --check

format: ## Apply ruff formatting and safe lint fixes
	uv run ruff format
	uv run ruff check --fix

typecheck: ## mypy strict on src, tests and tools
	uv run mypy

test: ## pytest with coverage (needs Postgres on 127.0.0.1:5433)
	uv run pytest --cov --cov-report=term-missing:skip-covered

api-drift: ## Fail if frontend/openapi.json is out of date
	uv run python tools/export_openapi.py
	git diff --exit-code frontend/openapi.json

web-check: ## Frontend: Biome, TypeScript, production build
	cd frontend && npx biome ci . && npm run typecheck && npm run build

e2e: ## Browser tests with a fake API (first once: cd frontend && npx playwright install chromium)
	cd frontend && npm run build && npm run test:e2e

check: lint typecheck test api-drift web-check ## The fast checks of CI (CI also runs e2e, client drift and the Docker build)

api-client: ## After an API change: export the schema and regenerate the TypeScript client
	uv run python tools/export_openapi.py
	cd frontend && npm run generate

context: ## Rebuild claude_context.md (the whole project in one file, for teaching)
	uv run python tools/make_context.py

data: ## Check the dev tickets and print a summary (no AI calls)
	uv run python -m helpdesk.domain.tickets

index: ## Rebuild data/kb_index.json after a knowledge-base change (embedding calls, free tier)
	uv run python -m helpdesk.retrieval.search

# Evals call the Gemini model (daily quota), or with PROVIDER=ollama a free model on this computer:
# classifier only, needs MODEL, never a locked set (ADR 0027). SET: dev (default), web (site-only questions), extra, or test, realistic, final (locked: measure only, never tune).
SUITE ?=
SET ?=
LEVEL ?=
MODEL ?=
RUNS ?=
PROVIDER ?=
eval: ## One eval, versioned in eval/: make eval SUITE=classifier|pipeline|retrieval|security|general [SET=..] [LEVEL=..] [MODEL=..] [RUNS=..] [PROVIDER=gemini|ollama]
	uv run python -m helpdesk.evals $(SUITE) $(if $(SET),--set $(SET)) $(if $(LEVEL),--level $(LEVEL)) $(if $(MODEL),--model $(MODEL)) $(if $(RUNS),--runs $(RUNS)) $(if $(PROVIDER),--provider $(PROVIDER))

compare-models: ## Write docs/model-comparison.md from the saved dev results in eval/ (no model calls)
	uv run python -m helpdesk.evals.compare
