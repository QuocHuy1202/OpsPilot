.PHONY: help up down logs lint test build

help:
	@echo "OpsPilot targets:"
	@echo "  make up       - Build and start core services"
	@echo "  make down     - Stop services"
	@echo "  make lint     - Run backend and frontend linters/typechecks"
	@echo "  make test     - Run backend and frontend tests/builds"
	@echo "  make logs     - Tail Docker Compose logs"

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f

lint:
	cd backend && ruff check app tests migrations && ruff format --check app tests migrations && mypy app
	cd frontend && npm run lint && npm run format:check && npm run typecheck

test:
	cd backend && alembic upgrade head --sql > /dev/null && pytest
	cd frontend && npm run build

build:
	docker compose build
