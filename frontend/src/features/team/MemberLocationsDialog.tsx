import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

import { apiRequest, type Member } from "@/api/workspace";
import { FormDialog } from "@/components/FormDialog";

import { LocationChecklist, NO_LOCATION } from "./LocationChecklist";

/** Change which locations a team member works at (US-04, RT-164). */
export function MemberLocationsDialog({
  member,
  onClose,
  onSaved,
}: {
  member: Member;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [chosen, setChosen] = useState(member.location_ids);
  const [error, setError] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: () =>
      apiRequest<Member>(`/api/v1/org/members/${member.id}`, {
        method: "PATCH",
        body: JSON.stringify({ location_ids: chosen }),
      }),
    onSuccess: onSaved,
    onError: (err) => setError(err instanceof Error ? err.message : "Could not save."),
  });

  return (
    <FormDialog
      title={`Locations for ${member.name}`}
      description="They only see items at these locations."
      error={error}
      busy={save.isPending}
      submitLabel={save.isPending ? "Saving…" : "Save"}
      onClose={onClose}
      onSubmit={() => {
        if (chosen.length === 0) return setError(NO_LOCATION);
        setError(null);
        save.mutate();
      }}
    >
      <LocationChecklist chosen={chosen} onChange={setChosen} />
    </FormDialog>
  );
}
