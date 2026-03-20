PYTHON ?= .venv312/bin/python

.PHONY: install dev test seed migrate lint demo telegram-bot telegram-alerts

install:
	python -m venv .venv
	. .venv/bin/activate && pip install -e .[dev]

dev:
	$(PYTHON) -m uvicorn app.main:app --reload

test:
	$(PYTHON) -m pytest -q

seed:
	$(PYTHON) -m app.db.seed

migrate:
	alembic upgrade head

lint:
	$(PYTHON) -m compileall app tests

demo:
	@echo "Seeded demo flow:"
	@echo "  1. make migrate"
	@echo "  2. make seed"
	@echo "  3. make dev"
	@echo "  4. Open /api/demo/overview"
	@echo "  5. Explore /api/demo/scenarios"

telegram-bot:
	$(PYTHON) -m app.integrations.telegram.bot

telegram-alerts:
	$(PYTHON) -m app.integrations.telegram.alerts
