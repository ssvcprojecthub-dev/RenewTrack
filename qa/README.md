# QA — RenewTrack

Owned by the QA intern. Strategy: [docs/architecture/07-testing-strategy.md](../docs/architecture/07-testing-strategy.md).

| Folder | Tool | Run |
|--------|------|-----|
| `e2e/` | Playwright (Python) — critical flows + accessibility | `pytest e2e --base-url http://localhost:5173` |
| `api/` | Postman collection for exploratory/manual API checks (automated API tests live in `backend/tests/api`) | Import into Postman |
| `load/` | Locust — 50 concurrent users, p95 < 500 ms | `make load` |
| `security/` | OWASP ZAP baseline config | `docker run -t ghcr.io/zaproxy/zaproxy:stable zap-baseline.py -t https://staging...` |

Setup: `pip install -r requirements.txt && playwright install chromium`
