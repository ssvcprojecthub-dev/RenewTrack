# Project tracker

| File | Role |
|------|------|
| `tracker.json` | **Source of truth**: 406 issues imported from the task-list workbook, with status, dates, PR links and an activity log |
| `tracker.py` | CLI (standard library only): update statuses, show next items, render the report, CI hooks |
| `source/RenewTrack-Task-List.xlsx` | Original Jira task list (re-import with `python tracker/tracker.py import tracker/source/RenewTrack-Task-List.xlsx`; existing progress is kept) |
| `../Project_Tracker.md` | **Generated** report. Never edit by hand; CI fails if it doesn't match `tracker.json` |

## How it updates

```
developer finishes RT-141 ──► PR body: "Completes: RT-141, RT-142"
        │                        │
        │                        ├─ CI (ci.yml / tracker job): ids exist? are tasks, not stories?
        │                        └─ merge to main ─► tracker.yml action ─► tracker.py from-pr
        │                                                     └─► commits tracker.json + Project_Tracker.md
        └─ no PR (meeting, report, interview)? ─► python tracker/tracker.py done RT-21 ─► commit
```

Stories (features), epics and sprints are never set directly: they roll up from their tasks.
A feature becomes ✅ Done when all of its sub-tasks (backend, frontend, tests, QA acceptance) are done.

## One-time setup

- **Branch protection:** the action commits to `main` as `github-actions[bot]`. Either allow GitHub
  Actions to bypass the PR rule, or create a fine-grained token with *Contents: write* and save it as
  the `TRACKER_TOKEN` repository secret.
- **Start date:** set `meta.start_date` in `tracker.json` to the Monday of week 1 (e.g. `"2027-01-04"`)
  to turn on the "current week" marker and the behind-schedule count.
- **GitHub logins:** map logins to names in `meta.github_users`, e.g. `{"surya-dev": "Surya"}`,
  so merged PRs are credited to the right person.
