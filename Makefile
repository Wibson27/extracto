.PHONY: help up down build logs migrate test test-unit lint fmt clean

help:
	@echo "extracto — LLM-powered invoice extraction with eval suite"
	@echo ""
	@echo "  make up              Build and start all services"
	@echo "  make down            Stop everything"
	@echo "  make build           Rebuild images"
	@echo "  make logs            Tail all service logs"
	@echo "  make migrate         Run Alembic migrations"
	@echo "  make test            Run full test suite (needs Docker)"
	@echo "  make test-unit       Run unit tests only (no Docker)"
	@echo "  make lint            Run ruff linter"
	@echo "  make fmt             Format with ruff"
	@echo "  make clean           Remove containers, volumes, images"
	@echo "  make psql            Open psql against extracto DB"

up:
	docker compose --env-file .env up --build -d
	@echo ""
	@echo "API docs:       http://localhost:8001/docs"
	@echo "MinIO console:  http://localhost:9001"

down:
	docker compose down

build:
	docker compose build

logs:
	docker compose logs -f --tail=100

migrate:
	docker compose exec api alembic upgrade head

test:
	docker compose exec api pytest -v --tb=short tests/

test-unit:
	python -m pytest tests/unit/ -v --tb=short

lint:
	ruff check extracto tests

fmt:
	ruff format extracto tests
	ruff check --fix extracto tests

clean:
	docker compose down -v --rmi local

psql:
	docker compose exec db psql -U extracto -d extracto
