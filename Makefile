.PHONY: help install dev-up dev-down lint typecheck test schema schema-check migrate

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

install: ## Install all dependencies
	pnpm install
	uv sync --all-packages

dev-up: ## Start dev infrastructure (Postgres, Redis, MinIO, Keycloak)
	cd infra && docker compose up -d

dev-down: ## Stop dev infrastructure
	cd infra && docker compose down

dev-logs: ## Tail dev infrastructure logs
	cd infra && docker compose logs -f

lint: ## Run linters
	pnpm run lint
	uv run ruff check .
	uv run ruff format --check .

lint-fix: ## Auto-fix lint issues
	pnpm run lint:fix
	uv run ruff check --fix .
	uv run ruff format .

typecheck: ## Type-check TypeScript and Python
	pnpm run typecheck
	uv run mypy services/ packages/ || true

test: ## Run all tests
	pnpm run test
	uv run pytest

schema: ## Generate TypeScript/Python types from JSON Schema
	pnpm run schema:generate

schema-check: ## Verify generated types are in sync
	pnpm run schema:check

migrate: ## Run Django migrations
	cd services/core && uv run python manage.py migrate

migrations: ## Make Django migrations
	cd services/core && uv run python manage.py makemigrations
