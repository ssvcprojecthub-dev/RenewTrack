import { Link } from "react-router-dom";

const LINK =
  "rounded-lg border border-slate-300 bg-white px-3 py-1.5 font-semibold text-slate-700 hover:bg-slate-50";

/** "Showing 26–50 of 130", with links to the pages before and after. */
export function Pagination({
  page,
  pageSize,
  total,
  href,
}: {
  page: number;
  pageSize: number;
  total: number;
  href: (page: number) => string;
}) {
  const last = Math.ceil(total / pageSize);
  const toTop = () => document.getElementById("page-title")?.scrollIntoView?.({ block: "end" });
  return (
    <nav
      aria-label="Pages"
      className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 px-5 py-3 text-sm text-slate-600"
    >
      <p role="status">
        Showing {(page - 1) * pageSize + 1}–{Math.min(page * pageSize, total)} of {total}
      </p>
      {last > 1 && (
        <div className="flex items-center gap-3">
          {page > 1 && (
            <Link to={href(page - 1)} onClick={toTop} className={LINK}>
              Previous
            </Link>
          )}
          <span>
            Page {page} of {last}
          </span>
          {page < last && (
            <Link to={href(page + 1)} onClick={toTop} className={LINK}>
              Next
            </Link>
          )}
        </div>
      )}
    </nav>
  );
}
