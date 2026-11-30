.PHONY: dev down test integration-test lint migrate seed scan worker

dev:
	docker compose up --build

down:
	docker compose down

test:
	cd backend && uv run --extra dev pytest

integration-test:
	cd backend && uv run --extra dev pytest tests/integration

lint:
	cd backend && uv run --extra dev ruff check app tests
	cd backend && uv run --extra dev mypy app tests
	cd frontend && npm run lint

migrate:
	docker compose exec -T api alembic upgrade head

seed:
	@echo "No seed data is required; users create accounts through the API."

scan:
	cd backend && uv run --extra dev pip-audit
	cd frontend && npm audit

worker:
	cd backend && uv run python -m app.workers.phase6
