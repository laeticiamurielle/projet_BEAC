.PHONY: install dev-install ingest run test lint front front-build

install:
	pip install -r requirements.txt

dev-install:
	pip install -r requirements-dev.txt

ingest:
	python scripts/ingest.py --source data/raw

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
