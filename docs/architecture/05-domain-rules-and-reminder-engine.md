# 05 — Domain Rules & Reminder Engine

The rules in this page are implemented as **pure functions** in
`backend/app/domain/` and covered by `backend/tests/unit/domain/`. Any change
to a rule here must change its tests in the same PR.

## 1. Status calculation (PRD §8.1)

Input: `expiry_date: date`, `today_local: date` (today in the **location's**
time zone), `archived: bool`, `thresholds` (org-configurable, defaults 7/30/90).

```
days = (expiry_date - today_local).days

archived          → ARCHIVED
days < 0          → EXPIRED
0  <= days <= 7   → EXPIRING_7
8  <= days <= 30  → EXPIRING_30
31 <= days <= 90  → EXPIRING_90
days > 90         → HEALTHY
```

The item expires at the **end** of its expiry date, local time — an item
expiring today is "Expiring in 7" (0 days left), not "Expired".

Implementation: [`app/domain/status.py`](../../backend/app/domain/status.py)

## 2. Renewal cycles (PRD US-08)

| `cycle_type` | Next expiry from previous expiry `E` |
|--------------|--------------------------------------|
| `none` | user must enter the new date |
| `monthly` | `E + 1 month` |
| `quarterly` | `E + 3 months` |
| `yearly` | `E + 12 months` |
| `custom` | `E + N days`, N from 1 to 3650, required (also a database check) |

**Month-end rule ("sticky end of month")**: adding months clamps to the last
day of the target month, and if `E` was the last day of its month the result is
the last day of the target month.

| E | +1 month | Why |
|---|----------|-----|
| 2027-01-31 | 2027-02-28 | clamp |
| 2027-02-28 | 2027-03-31 | E was month-end → stays month-end |
| 2028-02-29 | +12 → 2029-02-28 | leap-year clamp |
| 2027-01-15 | 2027-02-15 | normal |

Computed next expiry is a **suggestion**; the user always confirms the actual
date printed on the new certificate (US-09).

The API returns it as `suggested_next_expiry` on `GET /items/{id}`. The forms calculate it as
the user types with a copy of the same rules; both run the same test cases.

Implementation: [`app/domain/recurrence.py`](../../backend/app/domain/recurrence.py),
[`lib/recurrence.ts`](../../frontend/src/lib/recurrence.ts)

## 3. Renewal workflow (US-09)

Single DB transaction in `ItemService.renew()`:

1. Lock item row (`SELECT ... FOR UPDATE`).
2. Validate permission and `new_expiry_date > current_cycle.expiry_date`
   (`confirm_earlier_date` allows an earlier one, if the recorded date was wrong; the same
   date is always refused, so a renewal sent twice counts once).
3. Mark current cycle `is_current = false, renewed_at, renewed_by`.
4. Insert new cycle `is_current = true`; update item `current_cycle_id`,
   `current_expiry_date`.
5. `UPDATE reminder_logs SET status='cancelled' WHERE cycle_id = old AND status='pending'`.
6. Documents are uploaded after the renewal, and so belong to the new cycle.
7. Write audit entry `item.renewed` with old/new expiry and issue date.

Archived items cannot be renewed. Archiving an item cancels its pending reminders, as in step 5.

## 4. Reminder engine (PRD §8.2)

### 4.1 Offsets

Default rule: `offsets = [90, 60, 30, 14, 7, 1]`, `overdue_repeat_days = 3`,
`escalate_owner_after_days = 7`. Item-level rule overrides org default: it starts as a copy
of the default, and later changes to the default do not affect it.

Reminders go to the responsible person. If that person is no longer active, the
organization's owners get them instead. A change of schedule never brings back a step
earlier than the last one sent.

For an active cycle with expiry `E` in location TZ, at local date `T`:

- **Pre-expiry reminder** for offset `o` is due when `T >= E - o` **and**
  `T <= E` (if the item was created after the offset date passed, only the most
  recent missed offset fires — no burst of six emails on day one).
- **Overdue reminder** is due on `E + 1`, `E + 1 + 3k` while unrenewed; its
  `offset_days` is stored as a negative number (`-1`, `-4`, `-7`, ...).
- **Escalation to location manager** on `E + 1`: the manager chosen for the location
  (`manager_membership_id`), if active and able to open the item; otherwise everyone with the
  manager role at that location. If there is nobody, only the owners hear, on their day.
- **Escalation to owner** on `max(E, A) + escalate_owner_after_days`, where `A` is the day
  someone acknowledged the overdue item, if they did.

People hear of an escalation once per cycle, by email and in the app. Those who get the
overdue reminders themselves are left out.

**Acknowledging** (`POST /items/{id}/acknowledge`) says "I'm working on it". Whoever may renew
the item can do it once it has expired. Only the first time in a cycle counts, so it postpones
the owners' escalation but cannot prevent it. The other reminders continue.

Send time: reminders become due at **09:00 location local time** on their day,
converted to UTC for `scheduled_for`. The planner runs every 15 minutes, which
meets "sent within 15 minutes" (US-21).

Implementation: [`app/domain/reminders.py`](../../backend/app/domain/reminders.py)

### 4.2 Idempotency

`reminder_logs` unique key `(cycle_id, kind, offset_days, channel, recipient_user_id)`.
The planner computes due reminders and performs
`INSERT ... ON CONFLICT DO NOTHING RETURNING id`; only returned IDs are
enqueued. Re-running the planner, restarting workers, or overlapping beats
cannot create a second row, so cannot send twice.

The sender claims rows with `SELECT ... FOR UPDATE SKIP LOCKED WHERE status='pending'`,
so two workers never send the same row. It commits the claim (`status='sending'`) before the
email leaves. A worker that dies in between therefore never causes a second email; the row is
closed as `failed` after an hour, because nobody knows whether the email went out.

While claiming, it checks the item again: if it was renewed or archived, or the recipient was
deactivated, the row becomes `cancelled`. A `pending` row that nobody has touched for 30
minutes has lost its task, and the planner queues it again.

### 4.3 Retry & failure

- Transient failure → retry with exponential backoff (1 min, 5 min, 25 min): the first
  try and 3 more, then `status = failed`.
- Permanent failure / bounce webhook → `status = bounced`, in-app notification to
  the org's owners and admins.
- A stuck-pending monitor (rows `pending` or `sending` > 1 h) logs an error → Sentry alert.

### 4.4 Opt-out

Users may opt out of non-critical email: reminders more than 30 days before
expiry (and later the weekly summary). `escalation_*` and overdue reminders **cannot** be disabled.

### 4.5 In-app notifications (US-22)

Every reminder is also a notification in the app, for the same person. The planner writes both
in one transaction: a `reminder_logs` row with `channel='in_app'` and `status='sent'`, whose
unique key prevents repeats, and the notification itself. So it does not depend on the email,
nor on the opt-out. The text names the expiry date rather than the days left, since it may be
read much later.

Renewing or archiving an item, or giving it to someone else, marks its unread reminders as
read: nobody has to act on them any more. After a change of responsible person, managers and
owners keep their escalations, since the item is still overdue. Notices of undeliverable email stay unread.

## 5. Plan limits (US-28)

| Plan | Locations | Active items | Users |
|------|-----------|--------------|-------|
| free | 1 | 10 | 3 |
| starter/pro | unlimited | unlimited | unlimited |

Checked in services before create/import/invite/unarchive. When a limit is hit,
the request fails with `PLAN_LIMIT_*` and no data is changed or lost. CSV
import validates the whole file against the remaining quota before inserting.
