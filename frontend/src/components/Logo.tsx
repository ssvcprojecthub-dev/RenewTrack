import clsx from "clsx";
import { useId } from "react";

/**
 * RenewTrack brand mark: calendar (renewals & due dates) + check (compliance) + swoosh
 * (ongoing tracking). "color" for light backgrounds, "white" for the navy sidebar.
 */
export function LogoMark({
  variant = "color",
  className = "h-9 w-9",
}: {
  variant?: "color" | "white";
  className?: string;
}) {
  const id = useId().replace(/:/g, "");
  const white = variant === "white";
  return (
    <svg viewBox="0 0 64 64" className={className} aria-hidden="true" focusable="false">
      <defs>
        <linearGradient id={`${id}-body`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#1f7aff" />
          <stop offset="1" stopColor="#1743c4" />
        </linearGradient>
        <linearGradient id={`${id}-track`} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#2563eb" />
          <stop offset="0.7" stopColor="#14b8a6" />
          <stop offset="1" stopColor="#10b981" />
        </linearGradient>
      </defs>
      {white ? (
        <>
          <rect
            x="13"
            y="12"
            width="38"
            height="40"
            rx="8"
            fill="none"
            stroke="#fff"
            strokeWidth="4.5"
          />
          <path d="M22 8v9M42 8v9" stroke="#fff" strokeWidth="4.5" strokeLinecap="round" />
        </>
      ) : (
        <>
          <rect x="11" y="11" width="42" height="43" rx="9" fill={`url(#${id}-body)`} />
          <rect x="17" y="21" width="30" height="27" rx="4" fill="#f4f8ff" />
          <path d="M23 7v10M41 7v10" stroke="#1d4ed8" strokeWidth="5" strokeLinecap="round" />
          <path d="M23 7v10M41 7v10" stroke="#3b82f6" strokeWidth="2" strokeLinecap="round" />
        </>
      )}
      <path
        d="m24 34 6 6 11-12"
        fill="none"
        stroke={white ? "#fff" : "#1d4ed8"}
        strokeWidth="5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M57 22c4 7-6 19-22 26S6 57 4 51c-1-3 2-7 8-11"
        fill="none"
        stroke={white ? "#fff" : `url(#${id}-track)`}
        strokeWidth="4"
        strokeLinecap="round"
      />
    </svg>
  );
}

/** Mark + "Renew"/"Track" wordmark, with the optional tagline. */
export function Logo({
  variant = "color",
  tagline = false,
  size = "md",
}: {
  variant?: "color" | "white";
  tagline?: boolean;
  size?: "sm" | "md";
}) {
  const white = variant === "white";
  return (
    <span className="flex items-center gap-2.5">
      <LogoMark variant={variant} className={size === "sm" ? "h-8 w-8" : "h-10 w-10"} />
      <span className="leading-none">
        <span
          className={clsx(
            "block font-extrabold tracking-tight",
            size === "sm" ? "text-lg" : "text-xl",
          )}
        >
          <span className={white ? "text-white" : "text-[#0b1f4d]"}>Renew</span>
          <span className={white ? "text-white" : "text-brand-600"}>Track</span>
        </span>
        {tagline && (
          <span
            className={clsx(
              "mt-1 block whitespace-nowrap text-[0.65rem] tracking-[0.04em]",
              white ? "text-slate-300" : "text-slate-500",
            )}
          >
            Renewal &amp; Compliance Tracker
          </span>
        )}
      </span>
    </span>
  );
}
