## Tracker
<!-- List the tracker items this PR finishes (see Project_Tracker.md / `python tracker/tracker.py next <name>`).
     On merge they are marked ✅ Done automatically. Leave out items that are only partly done. -->
Completes: RT-

## What & why
<!-- Link the story: US-xx -->

## How to test

## Definition of Done (PRD §14.2)
- [ ] Code reviewed; CI green
- [ ] `Completes: RT-…` lists every tracker item this PR finishes
- [ ] Unit tests written and passing
- [ ] OpenAPI updated (schemas/summaries on new endpoints)
- [ ] Every new query goes through a `TenantRepository`
- [ ] Permission checked on the server for every new endpoint
- [ ] Migration is backward compatible (expand → contract)
- [ ] Audit entry written for security-relevant actions
- [ ] Screens: keyboard-accessible, labelled, status not shown by colour alone
