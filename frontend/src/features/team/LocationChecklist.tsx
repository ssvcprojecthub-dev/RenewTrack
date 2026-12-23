import { useQuery } from "@tanstack/react-query";

import { apiRequest, type LocationItem } from "@/api/workspace";
import { QueryError } from "@/components/QueryError";

export const NO_LOCATION = "Choose at least one location. Without one, they would see no items.";

export function useLocations() {
  return useQuery({
    queryKey: ["locations"],
    queryFn: () => apiRequest<LocationItem[]>("/api/v1/locations"),
  });
}

/** Which locations someone works at. */
export function LocationChecklist({
  chosen,
  onChange,
  disabled = false,
}: {
  chosen: string[];
  onChange: (ids: string[]) => void;
  disabled?: boolean;
}) {
  const locations = useLocations();
  return (
    <fieldset>
      <legend className="text-sm font-medium text-slate-700">Locations</legend>
      {locations.isPending ? (
        <p className="mt-1 text-sm text-slate-600">Loading locations…</p>
      ) : locations.isError ? (
        <QueryError error={locations.error} onRetry={() => void locations.refetch()} />
      ) : locations.data.length === 0 ? (
        <p className="mt-1 text-sm text-slate-600">
          Add a location first, then assign people to it.
        </p>
      ) : (
        <div className="mt-1.5 max-h-40 space-y-1 overflow-y-auto">
          {locations.data.map((l) => (
            <label key={l.id} className="flex items-center gap-2 py-1 text-sm">
              <input
                type="checkbox"
                checked={chosen.includes(l.id)}
                disabled={disabled}
                onChange={(e) =>
                  onChange(e.target.checked ? [...chosen, l.id] : chosen.filter((x) => x !== l.id))
                }
                className="h-4 w-4"
              />
              {l.name}
            </label>
          ))}
        </div>
      )}
    </fieldset>
  );
}
