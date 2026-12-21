import { STATUS_META } from "@/components/StatusBadge";

import type { StatusCount } from "./StatusCountCards";

const R = 42;
const CIRCUMFERENCE = 2 * Math.PI * R;

function pct(part: number, whole: number) {
  return whole === 0 ? 0 : (part / whole) * 100;
}

/**
 * Donut of active items by status plus a text legend (counts and shares), so the chart is never
 * the only way to read the numbers. "Compliant" = active items that are not expired.
 */
export function RenewalHealth({
  counts,
  scope,
}: {
  counts: readonly StatusCount[];
  /** Which items these are, e.g. "All locations". */
  scope: string;
}) {
  const known = counts.map((c) => ({ ...c, n: c.count ?? 0 }));
  const total = known.reduce((sum, c) => sum + c.n, 0);
  const active = known.filter((c) => c.status !== "archived");
  const activeTotal = active.reduce((sum, c) => sum + c.n, 0);
  const expired = known.find((c) => c.status === "expired")?.n ?? 0;
  const compliant = Math.round(pct(activeTotal - expired, activeTotal));

  let offset = 0;
  const arcs = active
    .filter((c) => c.n > 0)
    .map((c) => {
      const length = (c.n / activeTotal) * CIRCUMFERENCE;
      const arc = { status: c.status, length, offset };
      offset += length;
      return arc;
    });

  return (
    <section
      aria-labelledby="health-title"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
    >
      <h2 id="health-title" className="text-lg font-semibold">
        Renewal health
      </h2>
      <p className="text-sm text-slate-500">
        {scope} · {total} {total === 1 ? "item" : "items"}
      </p>

      <div className="relative mx-auto mt-4 h-44 w-44">
        <svg
          viewBox="0 0 100 100"
          className="h-full w-full -rotate-90"
          role="img"
          aria-label={`${compliant}% of active items are not expired`}
        >
          <circle cx="50" cy="50" r={R} fill="none" stroke="#eef2f6" strokeWidth="11" />
          {arcs.map((a) => (
            <circle
              key={a.status}
              cx="50"
              cy="50"
              r={R}
              fill="none"
              stroke={STATUS_META[a.status].chart}
              strokeWidth="11"
              strokeDasharray={`${a.length} ${CIRCUMFERENCE - a.length}`}
              strokeDashoffset={-a.offset}
            />
          ))}
        </svg>
        <div aria-hidden="true" className="absolute inset-0 grid place-items-center text-center">
          <div>
            <p className="text-3xl font-bold">{compliant}%</p>
            <p className="text-sm text-slate-600">Compliant</p>
          </div>
        </div>
      </div>

      <ul className="mt-5 space-y-2 text-sm">
        {known.map((c) => (
          <li key={c.status} className="flex items-center gap-2">
            <span
              aria-hidden="true"
              className="h-2.5 w-2.5 shrink-0 rounded-full"
              style={{ backgroundColor: STATUS_META[c.status].chart }}
            />
            <span className="flex-1 text-slate-700">
              {STATUS_META[c.status].label} ({c.n})
            </span>
            <span className="tabular-nums text-slate-600">{pct(c.n, total).toFixed(1)}%</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
