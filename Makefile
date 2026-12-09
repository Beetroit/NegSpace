SHELL := /bin/bash
.DEFAULT_GOAL := help

VENV := .venv
PY := $(VENV)/bin/python
NEGSPACE := $(VENV)/bin/negspace
PYTEST := $(VENV)/bin/pytest
UVICORN := $(VENV)/bin/uvicorn
MODE ?= quick

.PHONY: help init dev-backend dev-sandbox dev-frontend up down logs smoke audit bench export-snapshots test test-live lint clean

help: ## Print all available commands
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

init: ## Create root .venv (Python 3.13), install Python + frontend deps, create .env if missing
	uv venv --python 3.13 $(VENV)
	uv pip install --python $(PY) -e ".[dev]"
	@if [ -f frontend/package.json ]; then pnpm --dir frontend install; fi
	@if [ ! -f .env ]; then cp .env.example .env && echo "Created .env from .env.example"; fi

dev-backend: ## Run FastAPI backend with hot reload
	PYTHONPATH=backend $(UVICORN) negspace.api:app --reload --host 0.0.0.0 --port 8000

dev-sandbox: ## Run local sandbox execution microservice on :8090
	PYTHONPATH=backend $(PY) -m negspace.sandbox_server

dev-frontend: ## Run Next.js dev server
	pnpm --dir frontend dev

up: ## Build and start full 3-service Docker Compose stack
	docker compose up --build -d

down: ## Stop Docker Compose stack
	docker compose down

logs: ## Tail Docker Compose logs
	docker compose logs -f

smoke: ## Run live SubQ Savant 1.4 + Snap 1.3 + Sandbox contract smoke test
	$(NEGSPACE) smoke

audit: ## Run full 4M-context audit (usage: make audit REPO=<url_or_path>)
	$(NEGSPACE) audit "$(REPO)"

bench: ## Run NegSpaceBench (usage: make bench MODE=quick|full)
	$(NEGSPACE) bench --mode $(MODE)

export-snapshots: ## Export completed runs + bench results to frontend/public/snapshots/
	$(NEGSPACE) export-snapshots

test: ## Run backend pytest (excluding live_subq) + frontend typecheck & build
	$(PYTEST) -m "not live_subq"
	@if [ -f frontend/package.json ]; then pnpm --dir frontend exec tsc --noEmit --skipLibCheck && pnpm --dir frontend build; fi

test-live: ## Run opt-in live SubQ API contract tests
	$(PYTEST) -m live_subq

lint: ## Run ruff, pyrefly, ty, and frontend lint/typecheck
	uvx ruff check backend tests
	uvx ruff format --check backend tests
	uvx pyrefly check backend/negspace
	uvx ty check backend/negspace
	@if [ -f frontend/package.json ]; then pnpm --dir frontend lint && pnpm --dir frontend exec tsc --noEmit --skipLibCheck; fi

clean: ## Clean temp/cache artifacts (preserves .venv and .env)
	rm -rf .pytest_cache .ruff_cache .pyrefly backend/**/__pycache__ tests/__pycache__ frontend/.next
