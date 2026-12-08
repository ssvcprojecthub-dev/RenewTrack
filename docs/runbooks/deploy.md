# Runbook — Deploy & rollback

**Normal:** merge to `main` → CD publishes `api:<sha>`/`web:<sha>` → `deploy.sh staging <sha>` → smoke tests.
**Pilot:** tag `vX.Y.Z` on `main` → approve the `pilot` environment in GitHub Actions.

**Rollback:** `infra/scripts/rollback.sh <staging|pilot>` — redeploys the SHA in `/opt/renewtrack/.previous`.
Then open an incident note in `project-workspace/11_Project_Reports/` and a bug with severity.
