.PHONY: lock up down logs migrate seed test test-unit lint fmt e2e load openapi tracker track-done track-start track-review track-block track-next

up:            ## Start the full local stack
	docker compose up -d --build
down:
	docker compose down
logs:
	docker compose logs -f api worker beat
migrate:       ## Apply DB migrations
	docker compose run --rm migrate
revision:      ## New migration: make revision m="add tags"
	docker compose run --rm api alembic revision --autogenerate -m "$(m)"
seed:          ## Load industry templates
	docker compose run --rm api python -m app.seeds.templates
test:          ## Backend test suite with coverage
	docker compose run --rm api pytest --cov
test-unit:
	docker compose run --rm api pytest tests/unit
lint:
	docker compose run --rm api sh -c "ruff check . && mypy app && lint-imports"
	cd frontend && npm run lint && npm run typecheck
fmt:
	docker compose run --rm api ruff format .
	cd frontend && npm run format
E2E = docker compose -f docker-compose.yml -f qa/compose.e2e.yml
e2e:           ## Browser tests against the production images, in a throwaway stack
	$(E2E) build api migrate web tests
	$(E2E) run --rm tests; status=$$?; $(E2E) down -v; exit $$status
load:          ## Locust: 50 users (PRD §9.1)
	cd qa && locust -f load/locustfile.py --headless -u 50 -r 5 -t 5m --host http://localhost:8000
openapi:       ## Export the API contract to docs/api
	docker compose run --rm api python -c "import json;from app.main import app;print(json.dumps(app.openapi(),indent=2))" > docs/api/openapi.json

lock:          ## Regenerate pinned backend/requirements*.txt from pyproject.toml
	docker run --rm -v "$(CURDIR)/backend:/src" -w /src python:3.11-slim sh -c 	  "pip install -q pip-tools && 	   pip-compile -q --strip-extras --no-emit-index-url -o requirements.txt pyproject.toml && 	   pip-compile -q --strip-extras --no-emit-index-url --extra=dev -o requirements-dev.txt pyproject.toml"

# ---------- Project tracker (Project_Tracker.md is generated — never edit it by hand) ----------
tracker:       ## Regenerate Project_Tracker.md
	python tracker/tracker.py render
track-start:   ## make track-start ids="RT-141" by=Surya
	python tracker/tracker.py start $(ids) $(if $(by),--by "$(by)")
track-review:  ## make track-review ids="RT-141" pr=<url>
	python tracker/tracker.py review $(ids) $(if $(pr),--pr "$(pr)")
track-done:    ## make track-done ids="RT-141 RT-142" pr=<url> by=Surya
	python tracker/tracker.py done $(ids) $(if $(pr),--pr "$(pr)") $(if $(by),--by "$(by)")
track-block:   ## make track-block ids="RT-150" note="waiting for SMTP domain"
	python tracker/tracker.py block $(ids) --note "$(note)"
track-next:    ## make track-next who=Surya
	python tracker/tracker.py next $(who)
