import { useMutation, useQuery } from "@tanstack/react-query";
import { useId, useMemo, useState } from "react";

import { apiRequest, type LocationItem, type Member } from "@/api/workspace";
import { FormDialog } from "@/components/FormDialog";
import { browserTimezone, timezoneGroups } from "@/lib/timezones";

const INPUT =
  "mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-brand-600";
const LABEL = "block text-sm font-medium text-slate-700";

/** Add a location, or edit `location` when given (US-04, RT-165). */
export function LocationDialog({
  location,
  onClose,
  onSaved,
}: {
  location?: LocationItem;
  onClose: () => void;
  onSaved: (saved: LocationItem) => void;
}) {
  const [name, setName] = useState(location?.name ?? "");
  const [address, setAddress] = useState(location?.address ?? "");
  const [timezone, setTimezone] = useState(location?.timezone ?? browserTimezone());
  const initialManager = location?.manager_membership_id ?? "";
  const [managerId, setManagerId] = useState(initialManager);
  const [error, setError] = useState<string | null>(null);
  const id = useId();
  const groups = useMemo(
    () => timezoneGroups(location?.timezone ?? browserTimezone()),
    [location?.timezone],
  );

  const membersQuery = useQuery({
    queryKey: ["org-members"],
    queryFn: () => apiRequest<Member[]>("/api/v1/org/members"),
    retry: false,
  });

  const eligibleManagers = useMemo(() => {
    if (!Array.isArray(membersQuery.data)) return [];
    return membersQuery.data.filter((m) => m.status === "active" && m.role !== "viewer" && m.id);
  }, [membersQuery.data]);

  const save = useMutation({
    mutationFn: () => {
      const payload: Record<string, string | null> = {
        name: name.trim(),
        address: address.trim() || null,
        timezone,
      };
      // Only include manager_membership_id when chosen or changed so existing payloads stay minimal.
      if (location) {
        if (managerId !== initialManager) {
          payload.manager_membership_id = managerId || null;
        }
      } else if (managerId) {
        payload.manager_membership_id = managerId;
      }

      return apiRequest<LocationItem>(
        location ? `/api/v1/locations/${location.id}` : "/api/v1/locations",
        {
          method: location ? "PATCH" : "POST",
          body: JSON.stringify(payload),
        },
      );
    },
    onSuccess: onSaved,
    onError: (err) => setError(err instanceof Error ? err.message : "Could not save the location."),
  });

  return (
    <FormDialog
      title={location ? "Edit location" : "Add a location"}
      error={error}
      busy={save.isPending}
      submitLabel={save.isPending ? "Saving…" : location ? "Save changes" : "Add location"}
      onClose={onClose}
      onSubmit={() => {
        if (name.trim().length < 2) {
          return setError("Enter a location name (at least 2 characters).");
        }
        setError(null);
        save.mutate();
      }}
    >
      <div>
        <label htmlFor={`${id}-name`} className={LABEL}>
          Location name
        </label>
        <input
          id={`${id}-name`}
          value={name}
          maxLength={200}
          onChange={(e) => setName(e.target.value)}
          placeholder="Main Clinic"
          className={INPUT}
        />
      </div>
      <div>
        <label htmlFor={`${id}-address`} className={LABEL}>
          Address (optional)
        </label>
        <input
          id={`${id}-address`}
          value={address}
          maxLength={500}
          onChange={(e) => setAddress(e.target.value)}
          placeholder="123 High Street"
          className={INPUT}
        />
      </div>
      <div>
        <label htmlFor={`${id}-tz`} className={LABEL}>
          Time zone
        </label>
        <select
          id={`${id}-tz`}
          value={timezone}
          onChange={(e) => setTimezone(e.target.value)}
          aria-describedby={`${id}-tz-hint`}
          className={INPUT}
        >
          {groups.map(({ region, zones }) => (
            <optgroup key={region} label={region}>
              {zones.map((z) => (
                <option key={z.value} value={z.value}>
                  {z.label}
                </option>
              ))}
            </optgroup>
          ))}
        </select>
        <p id={`${id}-tz-hint`} className="mt-1 text-xs text-slate-600">
          Decides which day items here count as expired.
        </p>
      </div>
      <div>
        <label htmlFor={`${id}-manager`} className={LABEL}>
          Location manager (optional)
        </label>
        <select
          id={`${id}-manager`}
          value={managerId}
          onChange={(e) => setManagerId(e.target.value)}
          className={INPUT}
        >
          <option value="">Unassigned</option>
          {eligibleManagers.map((m) => (
            <option key={m.id} value={m.id}>
              {m.name} ({m.role})
            </option>
          ))}
        </select>
      </div>
    </FormDialog>
  );
}
