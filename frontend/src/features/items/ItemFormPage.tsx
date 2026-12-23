import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import {
  apiRequest,
  type Category,
  type ItemDetail,
  type LocationItem,
  type Member,
} from "@/api/workspace";
import { ArrowLeftIcon } from "@/components/icons";
import { useAuth } from "@/features/auth/AuthProvider";
import { can, canOnItem } from "@/features/auth/permissions";
import { NoAccess } from "@/features/auth/RequirePermission";
import { useMe } from "@/features/auth/useMe";

const CYCLES = ["none", "monthly", "quarterly", "half_yearly", "yearly", "custom"] as const;

// US-06, US-07
export function ItemFormPage() {
  const { itemId } = useParams();
  const isEdit = Boolean(itemId);
  const { role } = useAuth();
  const me = useMe().data;
  const navigate = useNavigate();
  const qc = useQueryClient();

  const [title, setTitle] = useState("");
  const [locationId, setLocationId] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [newCategory, setNewCategory] = useState("");
  const [responsibleId, setResponsibleId] = useState("");
  const [expiryDate, setExpiryDate] = useState("");
  const [issueDate, setIssueDate] = useState("");
  const [cycleType, setCycleType] = useState<(typeof CYCLES)[number]>("yearly");
  const [customDays, setCustomDays] = useState("");
  const [authority, setAuthority] = useState("");
  const [refNumber, setRefNumber] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);

  const titleId = useId();
  const locId = useId();
  const catId = useId();
  const ownerId = useId();
  const expId = useId();
  const issId = useId();
  const cycId = useId();
  const custId = useId();
  const authId = useId();
  const refId = useId();
  const notesId = useId();

  const locations = useQuery({
    queryKey: ["locations"],
    queryFn: () => apiRequest<LocationItem[]>("/api/v1/locations"),
  });
  const categories = useQuery({
    queryKey: ["categories"],
    queryFn: () => apiRequest<Category[]>("/api/v1/items/categories"),
  });
  const members = useQuery({
    queryKey: ["org-members"],
    queryFn: () => apiRequest<Member[]>("/api/v1/org/members"),
  });
  const existing = useQuery({
    queryKey: ["item", itemId],
    queryFn: () => apiRequest<ItemDetail>(`/api/v1/items/${itemId}`),
    enabled: isEdit,
  });

  useEffect(() => {
    if (existing.data) {
      setTitle(existing.data.title);
      setLocationId(existing.data.location_id);
      setCategoryId(existing.data.category_id);
      setResponsibleId(existing.data.responsible_user_id);
      setExpiryDate(existing.data.expiry_date);
      setIssueDate(existing.data.issue_date ?? "");
      setCycleType(existing.data.cycle_type as (typeof CYCLES)[number]);
      setCustomDays(existing.data.cycle_custom_days ? String(existing.data.cycle_custom_days) : "");
      setAuthority(existing.data.issuing_authority ?? "");
      setRefNumber(existing.data.reference_number ?? "");
      setNotes(existing.data.notes ?? "");
    }
  }, [existing.data]);

  useEffect(() => {
    if (!isEdit && !locationId && locations.data?.length) setLocationId(locations.data[0].id);
    if (!isEdit && !categoryId && categories.data?.length) setCategoryId(categories.data[0].id);
    if (!isEdit && !responsibleId && me) setResponsibleId(me.user_id);
  }, [isEdit, locationId, categoryId, responsibleId, locations.data, categories.data, me]);

  const createCategory = useMutation({
    mutationFn: (name: string) =>
      apiRequest<Category>("/api/v1/items/categories", {
        method: "POST",
        body: JSON.stringify({ name }),
      }),
    onSuccess: (cat) => {
      setCategoryId(cat.id);
      setNewCategory("");
      void qc.invalidateQueries({ queryKey: ["categories"] });
    },
  });

  const save = useMutation({
    mutationFn: async () => {
      if (isEdit) {
        return apiRequest<ItemDetail>(`/api/v1/items/${itemId}`, {
          method: "PATCH",
          body: JSON.stringify({
            title: title.trim(),
            category_id: categoryId,
            responsible_user_id: responsibleId,
            cycle_type: cycleType,
            cycle_custom_days: cycleType === "custom" ? Number(customDays) : null,
            issuing_authority: authority.trim() || null,
            reference_number: refNumber.trim() || null,
            notes: notes.trim() || null,
          }),
        });
      }
      return apiRequest<ItemDetail>("/api/v1/items", {
        method: "POST",
        body: JSON.stringify({
          title: title.trim(),
          location_id: locationId,
          category_id: categoryId,
          responsible_user_id: responsibleId,
          expiry_date: expiryDate,
          issue_date: issueDate || null,
          cycle_type: cycleType,
          cycle_custom_days: cycleType === "custom" ? Number(customDays) : null,
          issuing_authority: authority.trim() || null,
          reference_number: refNumber.trim() || null,
          notes: notes.trim() || null,
        }),
      });
    },
    onSuccess: (item) => {
      void qc.invalidateQueries({ queryKey: ["items"] });
      void qc.invalidateQueries({ queryKey: ["item", item.id] });
      navigate(`/items/${item.id}`, { replace: true });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Could not save item."),
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (title.trim().length < 2) return setError("Enter a title (at least 2 characters).");
    if (!locationId) return setError("Select or create a location first.");
    if (!categoryId) return setError("Select or create a category first.");
    if (!responsibleId) return setError("Select a responsible person.");
    if (!isEdit && !expiryDate) return setError("Choose an expiry date.");
    save.mutate();
  }

  if (isEdit) {
    if (!can(role, "items.write")) return <NoAccess />;
    if (existing.data && me && !canOnItem(role, me.user_id, "items.write", existing.data)) {
      return <NoAccess />;
    }
  }
  // Staff can only be responsible themselves; the API rejects anyone else.
  const people = (members.data ?? []).filter(
    (m) =>
      m.user_id === responsibleId ||
      (m.status === "active" && (role !== "staff" || m.user_id === me?.user_id)),
  );

  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-3xl">
      <Link
        to={isEdit ? `/items/${itemId}` : "/items"}
        className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900"
      >
        <ArrowLeftIcon className="h-4 w-4" />
        Back
      </Link>
      <h1 id="page-title" className="mt-3 text-2xl font-semibold sm:text-[2rem] sm:leading-10">
        {isEdit ? "Edit item" : "Add compliance item"}
      </h1>

      {!isEdit && locations.data?.length === 0 && (
        <p className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-status-exp30">
          {can(role, "locations.manage") ? (
            <>
              You need a location first.{" "}
              <Link to="/locations" className="font-semibold underline">
                Create a location
              </Link>
            </>
          ) : (
            "You aren't assigned to a location yet. Ask an owner or admin to add you to one."
          )}
        </p>
      )}

      {error && (
        <p
          role="alert"
          className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-status-expired"
        >
          {error}
        </p>
      )}

      <form
        onSubmit={onSubmit}
        className="mt-6 space-y-5 rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
      >
        <div>
          <label htmlFor={titleId} className="block text-sm font-medium text-slate-700">
            Title
          </label>
          <input
            id={titleId}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Fire Safety Certificate"
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-600"
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor={locId} className="block text-sm font-medium text-slate-700">
              Location
            </label>
            <select
              id={locId}
              disabled={isEdit}
              value={locationId}
              onChange={(e) => setLocationId(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm disabled:bg-slate-50"
            >
              {(locations.data ?? []).map((l) => (
                <option key={l.id} value={l.id}>
                  {l.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor={ownerId} className="block text-sm font-medium text-slate-700">
              Responsible person
            </label>
            <select
              id={ownerId}
              value={responsibleId}
              onChange={(e) => setResponsibleId(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              {people.map((m) => (
                <option key={m.user_id} value={m.user_id}>
                  {m.name} ({m.status === "active" ? m.email : m.status})
                </option>
              ))}
            </select>
          </div>
        </div>

        <div>
          <label htmlFor={catId} className="block text-sm font-medium text-slate-700">
            Category
          </label>
          <div className="mt-1 flex flex-wrap gap-2">
            <select
              id={catId}
              value={categoryId}
              onChange={(e) => setCategoryId(e.target.value)}
              className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              {(categories.data ?? []).map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <input
              aria-label="New category name"
              value={newCategory}
              onChange={(e) => setNewCategory(e.target.value)}
              placeholder="Or add new…"
              className="w-40 rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <button
              type="button"
              disabled={newCategory.trim().length < 2 || createCategory.isPending}
              onClick={() => createCategory.mutate(newCategory.trim())}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium hover:bg-slate-50 disabled:opacity-50"
            >
              Add
            </button>
          </div>
        </div>

        {!isEdit && (
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor={issId} className="block text-sm font-medium text-slate-700">
                Issue date (optional)
              </label>
              <input
                id={issId}
                type="date"
                value={issueDate}
                onChange={(e) => setIssueDate(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor={expId} className="block text-sm font-medium text-slate-700">
                Expiry date
              </label>
              <input
                id={expId}
                type="date"
                value={expiryDate}
                onChange={(e) => setExpiryDate(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor={cycId} className="block text-sm font-medium text-slate-700">
              Renewal cycle
            </label>
            <select
              id={cycId}
              value={cycleType}
              onChange={(e) => setCycleType(e.target.value as (typeof CYCLES)[number])}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm capitalize"
            >
              {CYCLES.map((c) => (
                <option key={c} value={c}>
                  {c.replace("_", " ")}
                </option>
              ))}
            </select>
          </div>
          {cycleType === "custom" && (
            <div>
              <label htmlFor={custId} className="block text-sm font-medium text-slate-700">
                Custom days
              </label>
              <input
                id={custId}
                type="number"
                min={1}
                value={customDays}
                onChange={(e) => setCustomDays(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          )}
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor={authId} className="block text-sm font-medium text-slate-700">
              Issuing authority (optional)
            </label>
            <input
              id={authId}
              value={authority}
              onChange={(e) => setAuthority(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor={refId} className="block text-sm font-medium text-slate-700">
              Reference number (optional)
            </label>
            <input
              id={refId}
              value={refNumber}
              onChange={(e) => setRefNumber(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
        </div>

        <div>
          <label htmlFor={notesId} className="block text-sm font-medium text-slate-700">
            Notes (optional)
          </label>
          <textarea
            id={notesId}
            rows={3}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div className="flex justify-end gap-3 pt-2">
          <Link
            to={isEdit ? `/items/${itemId}` : "/items"}
            className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
          >
            Cancel
          </Link>
          <button
            type="submit"
            disabled={save.isPending}
            className="rounded-lg bg-brand-600 px-5 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
          >
            {save.isPending ? "Saving…" : isEdit ? "Save changes" : "Create item"}
          </button>
        </div>
      </form>
    </section>
  );
}
