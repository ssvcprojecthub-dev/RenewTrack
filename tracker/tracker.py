#!/usr/bin/env python3
"""RenewTrack project tracker.

Single source of truth: tracker/tracker.json (imported once from the Jira task-list
workbook). Project_Tracker.md is GENERATED from it — never edit the Markdown by hand.

Common commands (run from the repo root):

  python tracker/tracker.py done RT-141 RT-142 --by Surya --pr https://github.com/.../pull/12
  python tracker/tracker.py start RT-143 --by Surya
  python tracker/tracker.py review RT-143 --pr <url>
  python tracker/tracker.py block RT-150 --note "waiting for SMTP domain"
  python tracker/tracker.py todo RT-150                 # reopen / unblock
  python tracker/tracker.py next Surya                  # what should Surya pick up next?
  python tracker/tracker.py show US-06                  # a story and its sub-tasks
  python tracker/tracker.py render                      # regenerate Project_Tracker.md
  python tracker/tracker.py render --check              # CI: fail if the Markdown is stale
  python tracker/tracker.py from-pr --event "$GITHUB_EVENT_PATH"   # CI: merged PR -> Done
  python tracker/tracker.py import "<workbook.xlsx>"    # (re)import; keeps existing progress

Every status-changing command re-renders Project_Tracker.md automatically.
IDs may be written as RT-141, 141, or a story's PRD reference (US-06).
Only the standard library is needed (openpyxl only for `import`).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = Path(__file__).resolve().parent / "tracker.json"
OUTPUT_FILE = ROOT / "Project_Tracker.md"

TODO, IN_PROGRESS, IN_REVIEW, DONE, BLOCKED = "To Do", "In Progress", "In Review", "Done", "Blocked"
STATUSES = (TODO, IN_PROGRESS, IN_REVIEW, BLOCKED, DONE)
ICON = {DONE: "✅", IN_REVIEW: "👀", IN_PROGRESS: "🔄", BLOCKED: "⛔", TODO: "⬜"}
SPRINT_ORDER = [
    "Sprint 0 (Wk 1-2)",
    "Sprint 1 (Wk 3-4)",
    "Sprint 2 (Wk 5-6)",
    "Sprint 3 (Wk 7)",
    "Sprint 4 (Wk 8)",
    "Stretch Backlog",
]
SPRINT_FOCUS = {
    "Sprint 0 (Wk 1-2)": "Discovery, planning, design, scaffolding",
    "Sprint 1 (Wk 3-4)": "Foundation: auth, orgs, roles, locations, items CRUD, first deploy",
    "Sprint 2 (Wk 5-6)": "Core features — feature freeze at end of week 6",
    "Sprint 3 (Wk 7)": "Hardening: bugs, performance, security, a11y, load",
    "Sprint 4 (Wk 8)": "Release, QA sign-off, pilot onboarding, handover",
    "Stretch Backlog": "Should-have items, outside MVP capacity",
}
LEAF_TYPES = ("Task", "Sub-task")  # carry hours and are worked directly
KEY_RE = re.compile(r"\bRT-(\d+)\b", re.I)
PR_DONE_LINE = re.compile(r"\b(done|complete[sd]?|close[sd]?|fix(e[sd])?|resolve[sd]?)\b", re.I)


# --------------------------------------------------------------------------- data


@dataclass
class Tracker:
    meta: dict[str, Any]
    issues: dict[int, dict[str, Any]]
    log: list[dict[str, Any]]

    # ---------- persistence ----------
    @classmethod
    def load(cls, path: Path = DATA_FILE) -> Tracker:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return cls(raw["meta"], {i["id"]: i for i in raw["issues"]}, raw.get("log", []))

    def save(self, path: Path = DATA_FILE) -> None:
        body = {
            "meta": self.meta,
            "issues": [self.issues[k] for k in sorted(self.issues)],
            "log": self.log,
        }
        path.write_text(json.dumps(body, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    # ---------- hierarchy ----------
    def children(self, issue_id: int) -> list[dict[str, Any]]:
        return [i for i in self.issues.values() if i["parent"] == issue_id]

    def leaves_under(self, issue_id: int) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for c in self.children(issue_id):
            kids = self.children(c["id"])
            out.extend(self.leaves_under(c["id"]) if kids else [c])
        return out

    def status(self, issue: dict[str, Any]) -> str:
        """Leaf status is stored; story/epic status is derived from its children."""
        kids = self.children(issue["id"])
        if not kids:
            return issue["status"]
        states = [self.status(k) for k in kids]
        if all(s == DONE for s in states):
            return DONE
        if any(s == BLOCKED for s in states):
            return BLOCKED
        if all(s in (IN_REVIEW, DONE) for s in states):
            return IN_REVIEW
        if any(s != TODO for s in states):
            return IN_PROGRESS
        return TODO

    def completed_on(self, issue: dict[str, Any]) -> str | None:
        """For a done parent: the date its last child finished."""
        if not self.children(issue["id"]):
            return issue.get("completed_on")
        if self.status(issue) != DONE:
            return None
        dates = [self.completed_on(c) for c in self.children(issue["id"])]
        return max((d for d in dates if d), default=None)

    # ---------- id resolution ----------
    def resolve(self, token: str) -> dict[str, Any]:
        t = token.strip().upper().rstrip(",")
        if t.startswith("US-"):
            hits = [i for i in self.issues.values() if i["type"] == "Story" and i["prd"] == t]
            if not hits:
                raise SystemExit(f"error: no story with PRD ref {t}")
            return hits[0]
        m = re.fullmatch(r"(?:RT-)?(\d+)", t)
        if not m or int(m.group(1)) not in self.issues:
            raise SystemExit(f"error: unknown issue {token!r}")
        return self.issues[int(m.group(1))]

    # ---------- mutations ----------
    def set_status(
        self,
        issue: dict[str, Any],
        new: str,
        *,
        by: str | None,
        pr: str | None,
        note: str | None,
        on: str,
        cascade: bool = False,
    ) -> list[int]:
        """Change a leaf's status. Parents are derived; use cascade=True to apply to all leaves."""
        if self.children(issue["id"]):
            if not cascade:
                open_leaves = [
                    f"RT-{x['id']}" for x in self.leaves_under(issue["id"]) if x["status"] != DONE
                ]
                raise SystemExit(
                    f"error: RT-{issue['id']} is a {issue['type']}; its status rolls up from its "
                    f"sub-items.\n  Mark those instead: {' '.join(open_leaves) or '(all done)'}\n"
                    "  or pass --all to apply to every sub-item."
                )
            changed: list[int] = []
            for leaf in self.leaves_under(issue["id"]):
                if leaf["status"] != new:
                    changed += self.set_status(leaf, new, by=by, pr=pr, note=note, on=on)
            return changed

        old = issue["status"]
        if old == new and not (pr or note):
            return []
        issue["status"] = new
        if new == IN_PROGRESS and not issue.get("started_on"):
            issue["started_on"] = on
        if new == DONE:
            issue["completed_on"] = on
            issue["completed_by"] = by or issue["assignee"]
            issue.setdefault("started_on", None)
            issue["started_on"] = issue["started_on"] or on
        elif old == DONE:  # reopened
            issue["completed_on"] = None
            issue["completed_by"] = None
        if pr:
            issue["pr"] = pr
        if note:
            issue["notes"] = note
        self.log.append(
            {
                "date": on,
                "id": issue["id"],
                "from": old,
                "to": new,
                "by": by or issue["assignee"],
                **({"pr": pr} if pr else {}),
                **({"note": note} if note else {}),
            }
        )
        return [issue["id"]]

    # ---------- queries ----------
    def deps_done(self, issue: dict[str, Any]) -> bool:
        return all(
            self.status(self.issues[d]) == DONE for d in issue["depends_on"] if d in self.issues
        )

    def next_up(self, person: str, limit: int = 5) -> list[dict[str, Any]]:
        mine = [
            i
            for i in self.issues.values()
            if i["assignee"] == person and i["type"] in LEAF_TYPES and i["status"] != DONE
        ]
        mine.sort(key=lambda i: (i["seq"] if i["seq"] is not None else 10_000, i["id"]))
        active = [i for i in mine if i["status"] in (IN_PROGRESS, IN_REVIEW, BLOCKED)]
        ready = [i for i in mine if i["status"] == TODO and self.deps_done(i)]
        return (active + ready)[:limit]

    def as_of(self) -> str:
        return max((e["date"] for e in self.log), default=self.meta.get("imported_on", ""))


# --------------------------------------------------------------------------- import


def _num(v: Any) -> float | None:
    if v in (None, ""):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _int(v: Any) -> int | None:
    n = _num(v)
    return int(n) if n is not None else None


def _deps(v: Any) -> list[int]:
    if v in (None, ""):
        return []
    return [int(float(x)) for x in re.split(r"[,\s]+", str(v)) if x.strip()]


def import_workbook(path: str, existing: Tracker | None) -> Tracker:
    try:
        import openpyxl
    except ImportError:
        raise SystemExit("error: `pip install openpyxl` to import the workbook") from None

    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    rows = list(wb["Jira Import"].iter_rows(values_only=True))
    header = rows[0]
    issues: dict[int, dict[str, Any]] = {}
    for r in rows[1:]:
        if not any(r):
            continue
        d = dict(zip(header, r, strict=False))
        iid = _int(d["Issue ID"])
        assert iid is not None
        week = d["Week"]
        issues[iid] = {
            "id": iid,
            "type": d["Issue Type"],
            "parent": _int(d["Parent ID"]),
            "epic": _int(d["Epic ID"]),
            "summary": str(d["Summary"]).strip(),
            "description": d["Description"],
            "acceptance": d["Acceptance Criteria"],
            "priority": d["Priority"],
            "component": d["Component"],
            "labels": d["Labels"],
            "assignee": d["Assignee"],
            "sprint": d["Sprint"],
            "week": _int(week) if _num(week) is not None else week,
            "story_points": _num(d["Story Points"]),
            "hours": _num(d["Estimate (h)"]),
            "prd": str(d["PRD Ref"]).strip() if d["PRD Ref"] not in (None, "") else None,
            "depends_on": _deps(d["Depends On (Issue IDs)"]),
            "seq": _int(d["Seq (order for assignee)"]),
            "status": TODO if d["Status"] in (None, "", "To Do") else d["Status"],
            "started_on": None,
            "completed_on": None,
            "completed_by": None,
            "pr": None,
            "notes": None,
        }
        # PRD refs like 8.3 come through as floats; keep them readable.
        p = issues[iid]["prd"]
        if p and re.fullmatch(r"\d+\.0", p):
            issues[iid]["prd"] = p[:-2]

    log: list[dict[str, Any]] = []
    meta = {
        "project": "RenewTrack",
        "source": Path(path).name,
        "imported_on": date.today().isoformat(),
        "start_date": None,  # Monday of Week 1, e.g. "2027-01-04" — enables schedule tracking
        "github_users": {},  # GitHub login -> assignee name, used by `from-pr`
    }
    if existing:  # keep progress for every issue that still exists
        meta = {**meta, **{k: existing.meta[k] for k in ("start_date", "github_users", "project")}}
        for iid, old in existing.issues.items():
            if iid in issues:
                for k in ("status", "started_on", "completed_on", "completed_by", "pr", "notes"):
                    issues[iid][k] = old[k]
        log = existing.log
    return Tracker(meta, issues, log)


# --------------------------------------------------------------------------- render


def bar(done: float, total: float, width: int = 20) -> str:
    if not total:
        return "`" + "░" * width + "` —"
    filled = round(width * done / total)
    return f"`{'█' * filled}{'░' * (width - filled)}` {100 * done / total:.0f}%"


def fmt_h(h: float) -> str:
    return f"{h:g}h"


def esc(s: Any) -> str:
    return str(s or "").replace("|", "\\|").replace("\n", " ")


def short(s: Any, n: int) -> str:
    s = esc(s)
    return s if len(s) <= n else s[: n - 1].rsplit(" ", 1)[0] + "…"


def rt(i: dict[str, Any]) -> str:
    return f"RT-{i['id']}"


def pr_link(pr: str | None) -> str:
    if not pr:
        return ""
    m = re.search(r"/pull/(\d+)", pr)
    return f"[#{m.group(1)}]({pr})" if m else esc(pr)


def current_week(t: Tracker) -> int | None:
    sd = t.meta.get("start_date")
    if not sd:
        return None
    days = (date.fromisoformat(t.as_of()) - date.fromisoformat(sd)).days
    return max(1, days // 7 + 1)


def render(t: Tracker) -> str:
    I = list(t.issues.values())  # noqa: E741
    leaves = [i for i in I if i["type"] in LEAF_TYPES]
    stories = [i for i in I if i["type"] == "Story"]
    epics = sorted((i for i in I if i["type"] == "Epic"), key=lambda e: e["id"])
    mvp_leaves = [i for i in leaves if i["sprint"] != "Stretch Backlog"]
    st = {i["id"]: t.status(i) for i in I}

    def hrs(items: list[dict[str, Any]], done_only: bool = False) -> float:
        return sum(i["hours"] or 0 for i in items if not done_only or st[i["id"]] == DONE)

    def sp(items: list[dict[str, Any]], done_only: bool = False) -> float:
        return sum(i["story_points"] or 0 for i in items if not done_only or st[i["id"]] == DONE)

    def ndone(items: list[dict[str, Any]]) -> int:
        return sum(st[i["id"]] == DONE for i in items)

    L: list[str] = []
    w = L.append
    as_of = t.as_of()
    wk = current_week(t)

    # ---------------- header
    w("# RenewTrack — Project Tracker\n")
    w(
        "> **Auto-generated** from [`tracker/tracker.json`](tracker/tracker.json) by "
        "`tracker/tracker.py`. **Do not edit this file by hand** — see "
        "[How to update](#how-to-update).\n"
    )
    w(f"**As of:** {as_of}  ·  **Source:** {esc(t.meta.get('source'))}  ·  ")
    w(
        "**Team:** Venu Thota (PO, Tech Lead, DevOps) · Surya · Nanda · Afisha · Narayana "
        "(developers) · Vishnu (QA)" + (f"  ·  **Current week:** {wk} of 8" if wk else "") + "\n"
    )

    # ---------------- overall
    counts = Counter(st[i["id"]] for i in leaves)
    w("## 1. Overall progress\n")
    w("| Measure | Done / Total | Progress |")
    w("|---|---|---|")
    w(
        f"| MVP work items (tasks + sub-tasks) | {ndone(mvp_leaves)} / {len(mvp_leaves)} "
        f"| {bar(ndone(mvp_leaves), len(mvp_leaves))} |"
    )
    w(
        f"| MVP effort (hours) | {fmt_h(hrs(mvp_leaves, True))} / {fmt_h(hrs(mvp_leaves))} "
        f"| {bar(hrs(mvp_leaves, True), hrs(mvp_leaves))} |"
    )
    mvp_stories = [s for s in stories if s["sprint"] != "Stretch Backlog"]
    w(
        f"| MVP features (user stories) | {ndone(mvp_stories)} / {len(mvp_stories)} "
        f"| {bar(ndone(mvp_stories), len(mvp_stories))} |"
    )
    w(
        f"| MVP story points | {sp(mvp_stories, True):g} / {sp(mvp_stories):g} "
        f"| {bar(sp(mvp_stories, True), sp(mvp_stories))} |"
    )
    w(
        f"| All items incl. stretch | {ndone(leaves)} / {len(leaves)} "
        f"| {bar(ndone(leaves), len(leaves))} |"
    )
    w("")
    w(
        "**Work items by status:** "
        + "  ·  ".join(
            f"{ICON[s]} {s}: **{counts.get(s, 0)}**"
            for s in (DONE, IN_REVIEW, IN_PROGRESS, BLOCKED, TODO)
        )
        + "\n"
    )

    # ---------------- schedule check
    if wk:
        planned = [i for i in mvp_leaves if isinstance(i["week"], int) and i["week"] < wk]
        late = [i for i in planned if st[i["id"]] != DONE]
        w(
            f"**Schedule:** {len(planned) - len(late)} of {len(planned)} items planned before "
            f"week {wk} are done — **{len(late)} behind plan** "
            f"({fmt_h(hrs(late))}).\n"
        )

    # ---------------- sprints
    w("## 2. Sprint progress\n")
    w("| Sprint | Focus | Items done | Hours done | Story points | Progress | Status |")
    w("|---|---|---|---|---|---|---|")
    for s in SPRINT_ORDER:
        sl = [i for i in leaves if i["sprint"] == s]
        ss = [i for i in stories if i["sprint"] == s]
        if not sl and not ss:
            continue
        d = ndone(sl)
        state = (
            DONE
            if d == len(sl)
            else (TODO if not any(st[i["id"]] != TODO for i in sl) else IN_PROGRESS)
        )
        w(
            f"| **{s}** | {SPRINT_FOCUS.get(s, '')} | {d} / {len(sl)} | "
            f"{fmt_h(hrs(sl, True))} / {fmt_h(hrs(sl))} | {sp(ss, True):g} / {sp(ss):g} | "
            f"{bar(d, len(sl), 12)} | {ICON[state]} {state} |"
        )
    w("")

    # ---------------- epics
    w("## 3. Epic progress\n")
    w("| Epic | Features | Items done | Hours done | Progress | Status |")
    w("|---|---|---|---|---|---|")
    for e in epics:
        el = t.leaves_under(e["id"])
        es = [s for s in stories if s["parent"] == e["id"]]
        feat = f"{ndone(es)} / {len(es)}" if es else "—"
        w(
            f"| {esc(e['summary'])} | {feat} | {ndone(el)} / {len(el)} | "
            f"{fmt_h(hrs(el, True))} / {fmt_h(hrs(el))} | {bar(ndone(el), len(el), 12)} | "
            f"{ICON[st[e['id']]]} {st[e['id']]} |"
        )
    w("")

    # ---------------- feature board
    w("## 4. Feature board (user stories)\n")
    w(
        "A feature is **Done** automatically when all of its sub-tasks (backend, frontend, unit, "
        "API and e2e tests, QA acceptance) are done.\n"
    )
    w("| Feature | Owner | Sprint | SP | Sub-tasks done | Progress | Status | Completed | PR |")
    w("|---|---|---|---|---|---|---|---|---|")
    for s in sorted(stories, key=lambda s: (s["prd"] or "", s["id"])):
        kids = t.children(s["id"])
        d = ndone(kids)
        prs = sorted({k["pr"] for k in kids if k.get("pr")})
        w(
            f"| **{esc(s['summary'])}** ({rt(s)}) | {s['assignee']} | {esc(s['sprint'])} | "
            f"{(s['story_points'] or 0):g} | {d} / {len(kids)} | {bar(d, len(kids), 10)} | "
            f"{ICON[st[s['id']]]} {st[s['id']]} | {t.completed_on(s) or ''} | "
            f"{' '.join(pr_link(p) for p in prs)} |"
        )
    w("")

    # ---------------- team
    w("## 5. Team progress\n")
    people = sorted({i["assignee"] for i in leaves}, key=lambda p: (p != "Venu Thota", p))
    w("| Person | Items done | In progress / review | Blocked | Hours done | Progress | Next up |")
    w("|---|---|---|---|---|---|---|")
    for p in people:
        pl = [i for i in leaves if i["assignee"] == p and i["sprint"] != "Stretch Backlog"]
        d = ndone(pl)
        act = sum(st[i["id"]] in (IN_PROGRESS, IN_REVIEW) for i in pl)
        blk = sum(st[i["id"]] == BLOCKED for i in pl)
        nxt = t.next_up(p, 1)
        nxt_s = f"{rt(nxt[0])} {short(nxt[0]['summary'], 70)}" if nxt else "—"
        w(
            f"| **{p}** | {d} / {len(pl)} | {act} | {blk} | "
            f"{fmt_h(hrs(pl, True))} / {fmt_h(hrs(pl))} | {bar(d, len(pl), 10)} | {nxt_s} |"
        )
    w(
        "\n_Counts cover MVP sprints only (stretch backlog excluded). “Next up” = first item in the "
        "person's sequence whose dependencies are done._\n"
    )

    # ---------------- attention
    w("## 6. Needs attention\n")
    blocked = [i for i in leaves if st[i["id"]] == BLOCKED]
    review = [i for i in leaves if st[i["id"]] == IN_REVIEW]
    doing = [i for i in leaves if st[i["id"]] == IN_PROGRESS]
    for title, items, extra in (
        (f"{ICON[BLOCKED]} Blocked", blocked, "notes"),
        (f"{ICON[IN_REVIEW]} In review", review, "pr"),
        (f"{ICON[IN_PROGRESS]} In progress", doing, "started_on"),
    ):
        w(f"**{title} ({len(items)})**\n")
        if not items:
            w("_None._\n")
            continue
        w("| Item | Owner | Sprint | Detail |")
        w("|---|---|---|---|")
        for i in sorted(items, key=lambda i: i["id"]):
            detail = (
                pr_link(i["pr"])
                if extra == "pr"
                else f"since {i['started_on']}"
                if extra == "started_on"
                else esc(i["notes"])
            )
            w(f"| {rt(i)} {esc(i['summary'])} | {i['assignee']} | {esc(i['sprint'])} | {detail} |")
        w("")

    # ---------------- activity log
    w("## 7. Recent activity\n")
    recent = list(reversed(t.log))[:25]
    if not recent:
        w("_No updates yet — the first completed task will appear here._\n")
    else:
        w("| Date | Item | Change | By | PR / note |")
        w("|---|---|---|---|---|")
        for e in recent:
            i = t.issues.get(e["id"], {"summary": "?", "id": e["id"]})
            w(
                f"| {e['date']} | RT-{e['id']} {short(i['summary'], 80)} | "
                f"{e['from']} → **{e['to']}** | {e['by']} | "
                f"{pr_link(e.get('pr'))} {esc(e.get('note'))} |"
            )
        w("")

    # ---------------- weekly burn
    w("## 8. Weekly plan vs. actual\n")
    w("| Week | Planned items | Done | Planned hours | Hours done | Progress |")
    w("|---|---|---|---|---|---|")
    for week in range(1, 9):
        wl = [i for i in mvp_leaves if i["week"] == week]
        w(
            f"| Week {week}{' ◀ now' if wk == week else ''} | {len(wl)} | {ndone(wl)} | "
            f"{fmt_h(hrs(wl))} | {fmt_h(hrs(wl, True))} | {bar(ndone(wl), len(wl), 12)} |"
        )
    w("")

    # ---------------- detailed checklist
    w("## 9. Detailed task list\n")
    w(
        "Grouped by sprint → epic → feature. Legend: "
        + " ".join(f"{v} {k}" for k, v in ICON.items())
        + "\n"
    )
    for s in SPRINT_ORDER:
        sl = [i for i in leaves if i["sprint"] == s]
        if not sl:
            continue
        d = ndone(sl)
        w(f"<details{' open' if 0 < d < len(sl) else ''}>")
        w(
            f"<summary><b>{s}</b> — {d} / {len(sl)} done · {fmt_h(hrs(sl, True))} / "
            f"{fmt_h(hrs(sl))}</summary>\n"
        )
        by_epic: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for i in sl:
            by_epic[i["epic"]].append(i)
        for eid in sorted(by_epic):
            ep = t.issues[eid]
            w(f"#### {esc(ep['summary'])}\n")
            groups: dict[int | None, list[dict[str, Any]]] = defaultdict(list)
            for i in by_epic[eid]:
                groups[i["parent"] if i["type"] == "Sub-task" else None].append(i)
            for parent, items in sorted(
                groups.items(), key=lambda kv: (kv[0] is not None, kv[0] or 0)
            ):
                indent = ""
                if parent is not None:
                    story = t.issues[parent]
                    w(
                        f"- {ICON[st[story['id']]]} **{esc(story['summary'])}** ({rt(story)}) — "
                        f"{story['assignee']} · {(story['story_points'] or 0):g} SP"
                    )
                    indent = "  "
                for i in sorted(
                    items,
                    key=lambda i: (
                        i["week"] if isinstance(i["week"], int) else 99,
                        i["seq"] or 999,
                        i["id"],
                    ),
                ):
                    box = "x" if st[i["id"]] == DONE else " "
                    tail = [i["assignee"], fmt_h(i["hours"] or 0)]
                    if isinstance(i["week"], int):
                        tail.append(f"W{i['week']}")
                    if st[i["id"]] != TODO:
                        tail.append(
                            f"{ICON[st[i['id']]]} {st[i['id']]}"
                            + (f" {i['completed_on']}" if st[i["id"]] == DONE else "")
                        )
                    if i.get("pr"):
                        tail.append(pr_link(i["pr"]))
                    w(f"{indent}- [{box}] `{rt(i)}` {esc(i['summary'])} — {' · '.join(tail)}")
            w("")
        w("</details>\n")

    # ---------------- how to update
    w("## How to update\n")
    w("""Status changes are recorded in `tracker/tracker.json`; this file is regenerated from it.

**Automatically (preferred):** put the tracker IDs in your PR description, e.g.

```
Completes: RT-141, RT-142
```

When the PR is merged into `main`, the **Project Tracker** GitHub Action marks those items
**Done** (with the PR link, author and date), regenerates this file and commits it.

**Manually** (from the repo root):

```bash
python tracker/tracker.py start  RT-143 --by Surya           # 🔄 In Progress
python tracker/tracker.py review RT-143 --pr <PR url>        # 👀 In Review
python tracker/tracker.py done   RT-143 --pr <PR url>        # ✅ Done
python tracker/tracker.py block  RT-150 --note "reason"      # ⛔ Blocked
python tracker/tracker.py next   Surya                       # what to pick up next
make track-done ids="RT-143 RT-144" pr=<PR url>              # same, via make
```

Stories, epics, sprints and all percentages roll up automatically. A feature is done when
every one of its sub-tasks is done (Definition of Done, PRD §14.2).
""")
    return "\n".join(L).rstrip() + "\n"


# --------------------------------------------------------------------------- CLI


def write_output(t: Tracker) -> None:
    OUTPUT_FILE.write_text(render(t), encoding="utf-8", newline="\n")


def cmd_set(args: argparse.Namespace, new: str) -> None:
    t = Tracker.load()
    on = args.date or date.today().isoformat()
    parents_before = {i["id"]: t.status(i) for i in t.issues.values() if t.children(i["id"])}
    changed: list[int] = []
    for tok in args.ids:
        for part in tok.split(","):
            if part.strip():
                changed += t.set_status(
                    t.resolve(part),
                    new,
                    by=args.by,
                    pr=args.pr,
                    note=args.note,
                    on=on,
                    cascade=args.all,
                )
    t.save()
    write_output(t)
    report_changes(t, changed, parents_before)


def report_changes(t: Tracker, changed: list[int], parents_before: dict[int, str]) -> None:
    """Print each change, then each story/epic that this command completed (once)."""
    for iid in changed:
        i = t.issues[iid]
        print(f"{ICON[i['status']]} RT-{iid} → {i['status']}: {i['summary']}")
    for pid, before in parents_before.items():
        p = t.issues[pid]
        if before != DONE and t.status(p) == DONE:
            print(f"🎉 {p['type']} complete: {p['summary']} (RT-{pid})")
    for p in (t.issues[x] for x in {t.issues[c]["parent"] for c in changed} if x):
        if t.status(p) != DONE:
            kids = t.children(p["id"])
            done = sum(t.status(k) == DONE for k in kids)
            print(f"   {p['type']} RT-{p['id']} {p['summary']}: {done}/{len(kids)} done")
    if not changed:
        print("No changes.")
    print(f"Updated {OUTPUT_FILE.name}")


def pr_item_ids(text: str) -> list[str]:
    """RT ids on lines like 'Completes: RT-141, RT-142' / 'Closes RT-9' / 'Tracker: RT-3'."""
    ids: list[str] = []
    for line in text.splitlines():
        if PR_DONE_LINE.search(line) or line.strip().lower().startswith("tracker"):
            ids += [f"RT-{n}" for n in KEY_RE.findall(line)]
    return list(dict.fromkeys(ids))


def cmd_lint_pr(args: argparse.Namespace) -> None:
    """CI check on open PRs: referenced ids must exist and be workable items (not stories)."""
    ids = pr_item_ids(f"{args.title or ''}\n{args.body or ''}")
    if not ids:
        print(
            "::warning::No 'Completes: RT-…' line in the PR description — "
            "the Project Tracker will not be updated when this PR merges."
        )
        return
    t = Tracker.load()
    errors = []
    for tok in ids:
        n = int(tok[3:])
        if n not in t.issues:
            errors.append(f"{tok} does not exist")
        elif t.children(n):
            leaves = " ".join(f"RT-{x['id']}" for x in t.leaves_under(n) if x["status"] != DONE)
            errors.append(
                f"{tok} is a {t.issues[n]['type']} (rolls up automatically); "
                f"list its finished sub-items instead: {leaves}"
            )
        elif t.issues[n]["status"] == DONE:
            print(f"::notice::{tok} is already Done.")
    if errors:
        for e in errors:
            print(f"::error::{e}")
        raise SystemExit(1)
    print(
        "Tracker items this PR completes: "
        + ", ".join(f"{tok} ({t.issues[int(tok[3:])]['summary']})" for tok in ids)
    )


def cmd_from_pr(args: argparse.Namespace) -> None:
    """Read a GitHub `pull_request` event; if merged, mark referenced RT ids Done."""
    ev = json.loads(Path(args.event).read_text(encoding="utf-8"))
    pr = ev.get("pull_request", ev)
    if not pr.get("merged"):
        print("PR not merged — nothing to do.")
        return
    ids = pr_item_ids(f"{pr.get('title') or ''}\n{pr.get('body') or ''}")
    if not ids:
        print("No 'Completes: RT-…' references found in the PR — tracker unchanged.")
        return
    t = Tracker.load()
    login = (pr.get("user") or {}).get("login", "")
    by = t.meta.get("github_users", {}).get(login) or login or None
    merged_at = (pr.get("merged_at") or datetime.now(UTC).isoformat())[:10]
    parents_before = {i["id"]: t.status(i) for i in t.issues.values() if t.children(i["id"])}
    changed: list[int] = []
    for tok in ids:
        try:
            issue = t.resolve(tok)
        except SystemExit as e:
            print(f"warning: {e}")
            continue
        changed += t.set_status(
            issue, DONE, by=by, pr=pr.get("html_url"), note=None, on=merged_at, cascade=False
        )
    t.save()
    write_output(t)
    report_changes(t, changed, parents_before)


def cmd_next(args: argparse.Namespace) -> None:
    t = Tracker.load()
    people = {i["assignee"] for i in t.issues.values()}
    match = [p for p in people if p.lower().startswith(args.person.lower())]
    if not match:
        raise SystemExit(f"error: unknown person {args.person!r}; one of {sorted(people)}")
    for i in t.next_up(match[0], args.n):
        deps = ", ".join(f"RT-{d}" for d in i["depends_on"]) or "none"
        print(
            f"{ICON[i['status']]} RT-{i['id']:<4} W{i['week']} {fmt_h(i['hours'] or 0):>4}  "
            f"{i['summary']}  (depends on: {deps})"
        )


def cmd_show(args: argparse.Namespace) -> None:
    t = Tracker.load()
    i = t.resolve(args.id)
    print(f"{ICON[t.status(i)]} RT-{i['id']} [{i['type']}] {i['summary']}")
    for k in (
        "assignee",
        "sprint",
        "week",
        "hours",
        "story_points",
        "prd",
        "depends_on",
        "started_on",
        "completed_on",
        "completed_by",
        "pr",
        "notes",
    ):
        if i.get(k) not in (None, [], ""):
            print(f"   {k:13} {i[k]}")
    for c in t.children(i["id"]):
        print(f"   {ICON[t.status(c)]} RT-{c['id']:<4} {c['assignee']:<11} {c['summary']}")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    for name in ("done", "start", "review", "block", "todo"):
        p = sub.add_parser(name, help=f"set status ({name})")
        p.add_argument("ids", nargs="+", help="RT-141, 141 or US-06")
        p.add_argument("--by", help="who did it (defaults to the assignee)")
        p.add_argument("--pr", help="pull request URL")
        p.add_argument("--note", help="short note (required context for block)")
        p.add_argument("--date", help="YYYY-MM-DD (default: today)")
        p.add_argument("--all", action="store_true", help="apply to every sub-item of a story/epic")

    p = sub.add_parser("render", help="regenerate Project_Tracker.md")
    p.add_argument("--check", action="store_true", help="exit 1 if the Markdown is out of date")
    p = sub.add_parser("import", help="(re)import the Jira task-list workbook")
    p.add_argument("xlsx")
    p = sub.add_parser("from-pr", help="CI: mark RT ids in a merged PR as done")
    p.add_argument("--event", default=os.environ.get("GITHUB_EVENT_PATH"))
    p = sub.add_parser("lint-pr", help="CI: validate RT ids referenced by an open PR")
    p.add_argument("--title", default="")
    p.add_argument("--body", default="")
    p = sub.add_parser("next", help="next ready items for a person")
    p.add_argument("person")
    p.add_argument("-n", type=int, default=5)
    p = sub.add_parser("show", help="details of an item")
    p.add_argument("id")

    args = ap.parse_args(argv)
    new_status = {
        "done": DONE,
        "start": IN_PROGRESS,
        "review": IN_REVIEW,
        "block": BLOCKED,
        "todo": TODO,
    }
    if args.cmd in new_status:
        if args.cmd == "block" and not args.note:
            raise SystemExit("error: --note is required when blocking (say what it's waiting on)")
        cmd_set(args, new_status[args.cmd])
    elif args.cmd == "render":
        t = Tracker.load()
        out = render(t)
        if args.check:
            current = OUTPUT_FILE.read_text(encoding="utf-8") if OUTPUT_FILE.exists() else ""
            if current != out:
                raise SystemExit(
                    "Project_Tracker.md is out of date. Run: python tracker/tracker.py render"
                )
            print("Project_Tracker.md is up to date.")
        else:
            OUTPUT_FILE.write_text(out, encoding="utf-8", newline="\n")
            print(f"Wrote {OUTPUT_FILE}")
    elif args.cmd == "import":
        t = import_workbook(args.xlsx, Tracker.load() if DATA_FILE.exists() else None)
        t.save()
        write_output(t)
        c = Counter(i["type"] for i in t.issues.values())
        print(f"Imported {len(t.issues)} issues: {dict(c)}")
    elif args.cmd == "from-pr":
        if not args.event:
            raise SystemExit("error: --event (or GITHUB_EVENT_PATH) is required")
        cmd_from_pr(args)
    elif args.cmd == "lint-pr":
        cmd_lint_pr(args)
    elif args.cmd == "next":
        cmd_next(args)
    elif args.cmd == "show":
        cmd_show(args)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # emoji on Windows consoles
    main()
