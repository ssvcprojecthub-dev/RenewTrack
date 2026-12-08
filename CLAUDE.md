# RenewTrack — instructions for AI Code

Read `README.md` and `CONTRIBUTING.md` first. Architecture: `docs/architecture/`, decisions: `docs/adr/`.

## Project tracker: keep it current (required)

`Project_Tracker.md` is generated from `tracker/tracker.json` by `tracker/tracker.py`.
**Never edit `Project_Tracker.md` by hand.**

Whenever you finish work that corresponds to a tracker item (a task or sub-task, `RT-<n>`):

1. Find the matching item(s): `python tracker/tracker.py show US-06` lists a feature's sub-tasks;
   `python tracker/tracker.py next <person>` lists someone's next items.
2. When you start an item, mark it started: `python tracker/tracker.py start RT-<n> --by "<person>"`.
3. When it is done (code merged-ready, tests passing, Definition of Done met), mark it done:
   `python tracker/tracker.py done RT-<n> [RT-<m> …] --by "<person>" [--pr <url>]`.
   The command regenerates `Project_Tracker.md`. Include both changed files in the same commit
   as the work.
4. Put `Completes: RT-<n>, RT-<m>` in every PR description so the merge updates the tracker.
5. Mark only the items that are actually finished. Stories and epics roll up on their own, so
   never pass `--all` unless the user asks. Partly done work stays 🔄 In Progress.
6. If work is blocked, record why: `python tracker/tracker.py block RT-<n> --note "…"`.

Tell the user which tracker items you updated and the new progress of the affected feature.

## Engineering rules (summary)

- Tenant tables only through `TenantRepository`; return 404 for other tenants' IDs.
- Permissions checked on the server (`backend/app/domain/permissions.py`).
- Never call `date.today()` in services/domain code; use `backend/app/core/clock.py`.
- Run backend checks in Docker (`make test`, `make lint`): Windows Application Control blocks
  compiled Python extensions in the local venv.
