# Contributing

## Workflow
0. Find your next item: `python tracker/tracker.py next <your name>` (or the **Next up** column in
   [Project_Tracker.md](Project_Tracker.md)). Mark it started: `python tracker/tracker.py start RT-141`.
1. Pick a GitHub issue (story `US-xx` or bug). Assign yourself.
2. Branch from `main`: `feat/US-06-create-item`, `fix/RT-42-calendar-tz`, `chore/...`.
3. Commit with [Conventional Commits](https://www.conventionalcommits.org): `feat(items): create item endpoint (US-06)`.
4. Open a PR early (draft). Fill in the template, including `Completes: RT-141, RT-142` for every
   tracker item the PR finishes. CI must be green; 1 approval (Tech Lead for paths in CODEOWNERS).
5. Squash-merge. `main` auto-deploys to staging, and the **Project Tracker** action marks the listed
   items ✅ Done and regenerates `Project_Tracker.md`. Work done outside a PR (meetings, reports,
   interviews) is marked with `python tracker/tracker.py done RT-…` and committed.

## Backend rules
- Routers are thin: validate → authorise → call **one** service method → return a schema.
- Business rules go in `app/domain` as pure functions with unit tests.
- SQL lives only in `app/repositories`; tenant models only via `TenantRepository`.
- Return **404** (not 403) for resources in another tenant or outside the user's scope.
- Write an audit entry for: item create/update/archive/renew, document upload/delete, role changes, logins.
- Schema changes: one Alembic revision per PR, reviewed by hand; expand → migrate → contract.

## Frontend rules
- Server state via TanStack Query; never store tokens in `localStorage`.
- Regenerate API types after backend changes: `npm run gen:api`.
- Every form field has a `<label>`; every status shows text, not colour alone; destructive actions confirm.

## Definition of Done (PRD §14.2)
Reviewed & merged with green CI · unit tests · OpenAPI documented · acceptance criteria verified by QA on staging · no open Critical/High bugs for the story.

## Feature freeze
No new features after the end of **week 6**. Weeks 7–8: fixes, hardening, release only.

## Project tracker
`Project_Tracker.md` is **generated** from `tracker/tracker.json` — never edit it by hand (CI fails if
they differ). Statuses: ⬜ To Do → 🔄 In Progress → 👀 In Review → ✅ Done, or ⛔ Blocked (with a note).
Stories, epics and sprints roll up automatically from their tasks. See `python tracker/tracker.py --help`.
