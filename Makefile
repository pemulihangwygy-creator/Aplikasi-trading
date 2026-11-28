.PHONY: install dev test lint build docker-up docker-down

install:
	cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
	cd frontend && npm install

dev:
	bash scripts/dev.sh

test:
	cd backend && .venv/bin/pytest -v
	cd frontend && npm test

lint:
	cd backend && .venv/bin/ruff check app tests
	cd frontend && npm run build

docker-up:
	docker compose up --build -d

docker-down:
	docker compose down
