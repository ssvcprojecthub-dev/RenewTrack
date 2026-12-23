# QA — RenewTrack

Owned by the QA intern. Strategy: [docs/architecture/07-testing-strategy.md](../docs/architecture/07-testing-strategy.md).

| Folder | Tool | Run |
|--------|------|-----|
| `e2e/` | Playwright (Python) — critical flows + accessibility | `make e2e` |
| `api/` | Postman collection for exploratory/manual API checks (automated API tests live in `backend/tests/api`) | Import into Postman |
| `load/` | Locust — 50 concurrent users, p95 < 500 ms | `make load` |
| `security/` | OWASP ZAP baseline config | `docker run -t ghcr.io/zaproxy/zaproxy:stable zap-baseline.py -t https://staging...` |

## Browser tests

`make e2e` needs only Docker. It builds the production images, starts them with an empty
database next to your development stack (`compose.e2e.yml`), runs the tests and removes
everything again. Without `make`:

```sh
docker compose -f docker-compose.yml -f qa/compose.e2e.yml build api migrate web tests
docker compose -f docker-compose.yml -f qa/compose.e2e.yml run --rm tests
docker compose -f docker-compose.yml -f qa/compose.e2e.yml down -v
```

For a failed test, `test-results/` holds a screenshot and a trace (open it at
<https://trace.playwright.dev>). CI keeps them as the `e2e-traces` artifact.

`e2e/support.py` has the helpers for reading emails, preparing data and signing in. Every test
creates its own organization, so tests don't depend on each other.

To run other checks here without Docker:
`pip install -r requirements.txt && playwright install chromium`
