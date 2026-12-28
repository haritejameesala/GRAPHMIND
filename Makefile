SHELL := /bin/bash

.PHONY: install-backend install-eval up down logs ps test lint eval-check eval-require-30 download-papers retrieval-eval clean purge-data frontend-check

install-backend:
	cd backend && python -m pip install -e ".[dev]"

install-eval:
	python -m pip install -r eval/requirements.txt

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f --tail=100

ps:
	docker compose ps

test:
	cd backend && python -m pytest -q

lint:
	ruff check backend/app backend/tests eval/scripts

eval-check:
	python eval/scripts/validate_dataset.py

eval-require-30:
	python eval/scripts/validate_dataset.py --require-complete-targets

download-papers:
	python eval/scripts/download_candidate_papers.py

retrieval-eval:
	python eval/scripts/compare_retrieval.py --mode both

frontend-check:
	cd frontend && npm run typecheck && npm run build

clean:
	docker compose down
	rm -rf frontend/.next frontend/node_modules

purge-data:
	@echo "WARNING: This removes the PostgreSQL, Neo4j and embedding-model Docker volumes."
	docker compose down -v
