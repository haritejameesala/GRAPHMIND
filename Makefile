SHELL := /bin/bash

.PHONY: install-dev up down logs ps test lint eval-check eval-require-30 download-papers dense-eval clean

install-dev:
	cd backend && python -m pip install -e ".[dev]"
	pip install -r eval/requirements.txt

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

dense-eval:
	python eval/scripts/run_dense_eval.py

clean:
	docker compose down -v
