SHELL := /bin/bash

.PHONY: up down logs ps test lint eval-check eval-require-30 clean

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
	ruff check backend/app backend/tests

eval-check:
	python eval/scripts/validate_dataset.py

eval-require-30:
	python eval/scripts/validate_dataset.py --require-minimum 30

clean:
	docker compose down -v
