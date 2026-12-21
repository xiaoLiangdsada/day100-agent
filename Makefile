init:
	python scripts/init_env.py
up:
	docker compose up -d --build
migrate:
	docker compose exec backend alembic upgrade head
test:
	cd backend && uv run pytest -q
	cd frontend && pnpm typecheck && pnpm lint && pnpm build
e2e:
	cd frontend && pnpm e2e
seed:
	docker compose exec -e DEMO_PASSWORD backend python -m app.seed
stop:
	docker compose stop
.PHONY: init up migrate test e2e seed stop
