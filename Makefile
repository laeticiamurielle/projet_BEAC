.PHONY: install dev-install ingest sync reindex run test lint front front-build

install:
	pip install -r requirements.txt

dev-install:
	pip install -r requirements-dev.txt

# Synchronise data/raw + URL de data/sources.yaml (incrémental : seuls les changements)
sync:
	python scripts/sync.py

ingest: sync

# Reconstruit tout l'index depuis zéro
reindex:
	python scripts/sync.py --reset

run:
	uvicorn app:app --reload --port 8000

test:
	pytest -q

lint:
	ruff check . && ruff format --check .

front:
	cd frontend && npm install && npm run dev

front-build:
	cd frontend && npm install && npm run build
