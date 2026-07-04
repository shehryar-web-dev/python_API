# =============================================================================
# Makefile  —  friendly shortcuts around docker compose.
# -----------------------------------------------------------------------------
# On Windows, run these from Git Bash / WSL, or use the raw `docker compose`
# commands shown in the README if `make` isn't installed.
# =============================================================================

COMPOSE = docker compose

.PHONY: help up down build logs ps migrate revision seed superuser \
        lint format test shell psql redis-cli

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
	 awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-14s\033[0m %s\n", $$1, $$2}'

up: ## Build + start the whole stack (dev, with hot reload)
	$(COMPOSE) up --build

down: ## Stop the stack and remove containers
	$(COMPOSE) down

down-v: ## Stop the stack AND delete the database volume
	$(COMPOSE) down -v

build: ## Build images
	$(COMPOSE) build

logs: ## Tail logs for all services
	$(COMPOSE) logs -f

ps: ## List running services
	$(COMPOSE) ps

migrate: ## Apply DB migrations
	$(COMPOSE) run --rm api alembic upgrade head

revision: ## Autogenerate a migration: make revision m="add x"
	$(COMPOSE) run --rm api alembic revision --autogenerate -m "$(m)"

seed: ## Load idempotent demo data
	$(COMPOSE) run --rm api python -m scripts.seed

superuser: ## Create a superuser: make superuser e=admin@x.com p=secret
	$(COMPOSE) run --rm api python -m scripts.create_superuser "$(e)" "$(p)"

lint: ## Run ruff + mypy
	$(COMPOSE) run --rm api sh -c "ruff check app tests && mypy app"

format: ## Auto-format with black + isort + ruff --fix
	$(COMPOSE) run --rm api sh -c "isort app tests && black app tests && ruff check --fix app tests"

test: ## Run the test suite with coverage
	$(COMPOSE) run --rm api pytest

shell: ## Open a shell in the api container
	$(COMPOSE) run --rm api sh

psql: ## Open a psql prompt
	$(COMPOSE) exec db psql -U taskman -d taskman

redis-cli: ## Open a redis-cli prompt
	$(COMPOSE) exec redis redis-cli
