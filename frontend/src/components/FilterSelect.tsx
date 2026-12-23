type Option = { id: string; name: string };

/** A labelled choice above a list. Choosing `any` means no filter. */
export function FilterSelect({
  label,
  value,
  any,
  options = [],
  onChange,
}: {
  label: string;
  value: string | null | undefined;
  /** The choice that means no filter. */
  any?: string;
  options?: readonly Option[];
  onChange: (value: string | undefined) => void;
}) {
  return (
    <label className="block min-w-0 text-xs font-medium text-slate-600">
      {label}
      <select
        value={options.find((o) => o.id === value)?.id ?? ""}
        onChange={(e) => onChange(e.target.value || undefined)}
        className="mt-1 block w-full truncate rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm font-normal text-slate-900 focus:border-brand-600"
      >
        {any && <option value="">{any}</option>}
        {options.map((o) => (
          <option key={o.id} value={o.id}>
            {o.name}
          </option>
        ))}
      </select>
    </label>
  );
}
