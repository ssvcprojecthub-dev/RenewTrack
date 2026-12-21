import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import { apiRequest, type CalendarData } from "@/api/workspace";
import { ArrowLeftIcon, ArrowRightIcon, CalendarIcon } from "@/components/icons";
import { QueryError } from "@/components/QueryError";
import { STATUS_META, type ItemStatus } from "@/components/StatusBadge";
import { formatDate } from "@/lib/dates";

function currentMonth(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

function shiftMonth(month: string, delta: number): string {
  const [y, m] = month.split("-").map(Number);
  const d = new Date(y, m - 1 + delta, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

function monthLabel(month: string): string {
  const [y, m] = month.split("-").map(Number);
  return new Date(y, m - 1, 1).toLocaleDateString(undefined, { month: "long", year: "numeric" });
}

// US-18
export function CalendarPage() {
  const [month, setMonth] = useState(currentMonth);
  const cal = useQuery({
    queryKey: ["calendar", month],
    queryFn: () => apiRequest<CalendarData>(`/api/v1/calendar?month=${month}`),
  });

  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-5xl">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-slate-500">Schedule</p>
          <h1 id="page-title" className="mt-1 text-2xl font-semibold sm:text-[2rem] sm:leading-10">
            Renewal Calendar
          </h1>
        </div>
        <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white p-1 shadow-sm">
          <button
            type="button"
            aria-label="Previous month"
            onClick={() => setMonth((m) => shiftMonth(m, -1))}
            className="rounded-md p-2 hover:bg-slate-100"
          >
            <ArrowLeftIcon className="h-4 w-4" />
          </button>
          <span className="min-w-36 text-center text-sm font-semibold">{monthLabel(month)}</span>
          <button
            type="button"
            aria-label="Next month"
            onClick={() => setMonth((m) => shiftMonth(m, 1))}
            className="rounded-md p-2 hover:bg-slate-100"
          >
            <ArrowRightIcon className="h-4 w-4" />
          </button>
        </div>
      </div>

      <div className="mt-6 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        {cal.isPending ? (
          <p className="p-6 text-slate-600">Loading calendar…</p>
        ) : cal.isError ? (
          <div className="p-5">
            <QueryError error={cal.error} onRetry={() => void cal.refetch()} />
          </div>
        ) : cal.data.days.length === 0 ? (
          <div className="p-8 text-center">
            <CalendarIcon className="mx-auto h-10 w-10 text-slate-400" />
            <p className="mt-2 font-medium text-slate-800">
              No renewals due in {monthLabel(month)}
            </p>
          </div>
        ) : (
          <ul className="divide-y divide-slate-200">
            {cal.data.days.map((day) => (
              <li key={day.date} className="p-4 sm:px-5">
                <p className="text-sm font-semibold text-slate-900">
                  <time dateTime={day.date}>{formatDate(day.date)}</time>
                  <span className="ml-2 font-normal text-slate-500">
                    ({day.count} {day.count === 1 ? "item" : "items"})
                  </span>
                </p>
                <ul className="mt-2 space-y-1.5">
                  {day.items.map((it) => {
                    const meta = STATUS_META[it.status as ItemStatus] ?? STATUS_META.healthy;
                    return (
                      <li key={it.id} className="flex flex-wrap items-center justify-between gap-2">
                        <Link
                          to={`/items/${it.id}`}
                          className="text-sm font-medium text-brand-700 hover:underline"
                        >
                          {it.title}
                        </Link>
                        <span
                          className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium ${meta.soft} ${meta.text} ${meta.border}`}
                        >
                          <meta.Icon className="h-3.5 w-3.5" />
                          {meta.label}
                        </span>
                      </li>
                    );
                  })}
                </ul>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
