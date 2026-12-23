import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import {
  apiRequest,
  type Category,
  type ItemDetail,
  type LocationItem,
  type Member,
} from "@/api/workspace";
import { AlertIcon, ArrowLeftIcon } from "@/components/icons";
import { QueryError } from "@/components/QueryError";
import { useAuth } from "@/features/auth/AuthProvider";
import type { Me } from "@/features/auth/fetchMe";
import { can, canLookAfter, canOnItem } from "@/features/auth/permissions";
import { NoAccess } from "@/features/auth/RequirePermission";
import { useMe } from "@/features/auth/useMe";
import { formatDate } from "@/lib/dates";
import { CYCLE_LABEL, suggestNextExpiry } from "@/lib/recurrence";

import type { RenewedState } from "./ItemDetailPage";
import type { CycleType } from "./types";

const CYCLES = Object.keys(CYCLE_LABEL) as CycleType[];

type Values = {
  title: string;
  location: string;
  responsible: string;
  category: string;
  issued: string;
  expiry: string;
  cycle: CycleType;
  days: string;
  authority: string;
  reference: string;
  notes: string;
};
type Field = keyof Values;
type Errors = Partial<Record<Field, string>>;

const validDays = (text: string) => {
  const days = Number(text);
  return Number.isInteger(days) && days >= 1 && days <= 3650;
};

/** The API checks the same things; these messages say what to do about it. */
export function validate(v: Values, isEdit: boolean): Errors {
  const errors: Errors = {};
  if (v.title.trim().length < 2) errors.title = "Enter a title of at least 2 characters.";
  if (!v.location) errors.location = "Choose a location.";
  if (!v.responsible) errors.responsible = "Choose who is responsible.";
  if (!v.category) errors.category = "Choose a category, or add a new one.";
  if (!isEdit && !v.expiry) errors.expiry = "Enter the expiry date.";
  if (!isEdit && v.issued && v.expiry && v.issued >= v.expiry) {
    errors.issued = "The issue date must be before the expiry date.";
  }
  if (v.cycle === "custom" && !validDays(v.days)) {
    errors.days = "Enter a whole number of days from 1 to 3650.";
  }
  return errors;
}

// US-06, US-07
export function ItemFormPage() {
  const { itemId } = useParams();
  const { role } = useAuth();
  const me = useMe();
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
    enabled: Boolean(itemId),
    gcTime: 0, // always start from what is saved now, not from an earlier visit
  });

  if (!can(role, "items.write")) return <NoAccess />;
  const needed = [me, locations, categories, members, ...(itemId ? [existing] : [])];
  const failed = needed.find((q) => q.isError && !q.data);
  if (failed) return <QueryError error={failed.error} onRetry={() => void failed.refetch()} />;
  if (
    !me.data ||
    !locations.data ||
    !categories.data ||
    !members.data ||
    (itemId && !existing.data)
  ) {
    return (
      <p aria-busy="true" className="text-slate-600">
        Loading…
      </p>
    );
  }
  if (existing.data && !canOnItem(role, me.data.user_id, "items.write", existing.data)) {
    return <NoAccess />;
  }
  return (
    <ItemForm
      key={itemId ?? "new"}
      item={itemId ? existing.data : undefined}
      me={me.data}
      locations={locations.data}
      categories={categories.data}
      members={members.data}
    />
  );
}

type FormProps = {
  item?: ItemDetail;
  me: Me;
  locations: LocationItem[];
  categories: Category[];
  members: Member[];
};

function ItemForm({ item, me, locations, categories, members }: FormProps) {
  const isEdit = Boolean(item);
  const { role } = useAuth();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const id = useId();
  const form = useRef<HTMLFormElement>(null);

  /** Who may be chosen. Staff can only add items for themselves; the API enforces all of this. */
  const peopleAt = (locationId: string) =>
    members.filter(
      (m) =>
        m.user_id === item?.responsible_user_id ||
        (canLookAfter(m, locationId) && (role !== "staff" || m.user_id === me.user_id)),
    );
  const [values, setValues] = useState<Values>(() => {
    const location = item?.location_id ?? (locations.length === 1 ? locations[0].id : "");
    const mine = location && peopleAt(location).some((m) => m.user_id === me.user_id);
    return {
      title: item?.title ?? "",
      location,
      responsible: item?.responsible_user_id ?? (mine ? me.user_id : ""),
      category: item?.category_id ?? "",
      issued: item?.issue_date ?? "",
      expiry: item?.expiry_date ?? "",
      cycle: (item?.cycle_type as CycleType | undefined) ?? "yearly",
      days: item?.cycle_custom_days ? String(item.cycle_custom_days) : "",
      authority: item?.issuing_authority ?? "",
      reference: item?.reference_number ?? "",
      notes: item?.notes ?? "",
    };
  });
  const [errors, setErrors] = useState<Errors>({});
  const [newCategory, setNewCategory] = useState("");
  const people = values.location ? peopleAt(values.location) : [];

  function set(change: Partial<Values>) {
    setValues((v) => ({ ...v, ...change }));
    setErrors((e) => {
      const rest = { ...e };
      for (const field of Object.keys(change) as Field[]) delete rest[field];
      return rest;
    });
  }

  function chooseLocation(location: string) {
    const suitable = peopleAt(location).map((m) => m.user_id);
    const keep = [values.responsible, me.user_id].find((u) => suitable.includes(u));
    set({ location, ...(keep || values.responsible ? { responsible: keep ?? "" } : {}) });
  }

  const addCategory = useMutation({
    mutationFn: async (name: string) =>
      categories.find((c) => c.name.toLowerCase() === name.toLowerCase()) ??
      apiRequest<Category>("/api/v1/items/categories", {
        method: "POST",
        body: JSON.stringify({ name }),
      }),
    onSuccess: async (category) => {
      await qc.invalidateQueries({ queryKey: ["categories"] });
      set({ category: category.id });
      setNewCategory("");
    },
  });

  const save = useMutation({
    mutationFn: () => {
      const body = {
        title: values.title.trim(),
        category_id: values.category,
        responsible_user_id: values.responsible,
        cycle_type: values.cycle,
        cycle_custom_days: values.cycle === "custom" ? Number(values.days) : null,
        issuing_authority: values.authority.trim() || null,
        reference_number: values.reference.trim() || null,
        notes: values.notes.trim() || null,
      };
      return item
        ? apiRequest<ItemDetail>(`/api/v1/items/${item.id}`, {
            method: "PATCH",
            body: JSON.stringify(body),
          })
        : apiRequest<ItemDetail>("/api/v1/items", {
            method: "POST",
            body: JSON.stringify({
              ...body,
              location_id: values.location,
              expiry_date: values.expiry,
              issue_date: values.issued || null,
            }),
          });
    },
    onSuccess: (saved) => {
      void qc.invalidateQueries({ queryKey: ["items"] });
      void qc.invalidateQueries({ queryKey: ["calendar"] });
      void qc.invalidateQueries({ queryKey: ["notifications"] });
      const state: RenewedState = isEdit ? { updated: true } : { created: true };
      navigate(`/items/${saved.id}`, { replace: true, state });
    },
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    save.reset();
    const found = validate(values, isEdit);
    setErrors(found);
    // In the order of the page, not of the checks.
    const first = [...(form.current?.elements ?? [])].find(
      (el) => el instanceof HTMLElement && found[el.getAttribute("name") as Field],
    );
    if (first instanceof HTMLElement) first.focus();
    else save.mutate();
  }

  /** What every input needs to be tied to its label and its error. */
  const field = (name: Field) => ({
    id: `${id}-${name}`,
    name,
    value: values[name],
    "aria-invalid": errors[name] ? true : undefined,
    "aria-describedby": errors[name] ? `${id}-${name}-error` : undefined,
    onChange: (e: { target: { value: string } }) => set({ [name]: e.target.value }),
    className: clsx(
      "mt-1 w-full rounded-lg border bg-white px-3 py-2 text-sm focus:border-brand-600 disabled:bg-slate-50",
      errors[name] ? "border-status-expired" : "border-slate-300",
    ),
  });
  const labelled = (name: Field, label: string, input: ReactNode) => (
    <div>
      <label htmlFor={`${id}-${name}`} className="block text-sm font-medium text-slate-700">
        {label}
      </label>
      {input}
      {errors[name] && (
        <p
          id={`${id}-${name}-error`}
          className="mt-1.5 flex items-center gap-1 text-xs font-medium text-status-expired"
        >
          <AlertIcon className="h-3.5 w-3.5 shrink-0" />
          {errors[name]}
        </p>
      )}
    </div>
  );
  // The same suggestion as on the renewal page. Nothing until the dates and days make sense.
  const daysOk = values.cycle !== "custom" || validDays(values.days);
  const next = daysOk
    ? suggestNextExpiry(values.expiry, values.cycle, Number(values.days) || null)
    : null;
  const preview =
    values.cycle === "none"
      ? "You enter the new expiry date each time you renew."
      : next && `When you renew, ${formatDate(next)} is suggested as the next expiry date.`;
  const back = item ? `/items/${item.id}` : "/items";

  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-3xl">
      <Link
        to={back}
        className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900"
      >
        <ArrowLeftIcon className="h-4 w-4" />
        Back
      </Link>
      <h1 id="page-title" className="mt-3 text-2xl font-semibold sm:text-[2rem] sm:leading-10">
        {isEdit ? "Edit item" : "Add compliance item"}
      </h1>

      {!isEdit && locations.length === 0 && (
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

      <form
        ref={form}
        noValidate
        onSubmit={onSubmit}
        className="mt-6 space-y-5 rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
      >
        {labelled(
          "title",
          "Title",
          <input {...field("title")} maxLength={200} placeholder="Fire Safety Certificate" />,
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          {labelled(
            "location",
            "Location",
            <select
              {...field("location")}
              disabled={isEdit}
              onChange={(e) => chooseLocation(e.target.value)}
            >
              <option value="">Choose a location</option>
              {locations.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.name}
                </option>
              ))}
            </select>,
          )}
          {labelled(
            "responsible",
            "Responsible person",
            <select {...field("responsible")} disabled={!values.location}>
              <option value="">
                {values.location ? "Choose a person" : "Choose a location first"}
              </option>
              {people.map((m) => (
                <option key={m.user_id} value={m.user_id}>
                  {m.name} ({m.status === "active" ? m.email : m.status})
                </option>
              ))}
            </select>,
          )}
        </div>

        <div>
          {labelled(
            "category",
            "Category",
            <select {...field("category")}>
              <option value="">Choose a category</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>,
          )}
          <div className="mt-2 flex flex-wrap gap-2">
            <input
              aria-label="New category name"
              value={newCategory}
              maxLength={100}
              onChange={(e) => setNewCategory(e.target.value)}
              onKeyDown={(e) => {
                if (e.key !== "Enter") return;
                e.preventDefault(); // Enter here adds the category, not the item
                const name = newCategory.trim();
                if (name.length >= 2 && !addCategory.isPending) addCategory.mutate(name);
              }}
              placeholder="Or add new…"
              className="w-48 rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <button
              type="button"
              disabled={newCategory.trim().length < 2 || addCategory.isPending}
              onClick={() => addCategory.mutate(newCategory.trim())}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium hover:bg-slate-50 disabled:opacity-50"
            >
              Add category
            </button>
          </div>
          {addCategory.isError && (
            <p role="alert" className="mt-1.5 text-xs font-medium text-status-expired">
              The category was not added. {addCategory.error.message}
            </p>
          )}
        </div>

        {!isEdit && (
          <div className="grid gap-4 sm:grid-cols-2">
            {labelled(
              "issued",
              "Issue date (optional)",
              <input {...field("issued")} type="date" />,
            )}
            {labelled("expiry", "Expiry date", <input {...field("expiry")} type="date" />)}
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          {labelled(
            "cycle",
            "Renewal cycle",
            <select {...field("cycle")}>
              {CYCLES.map((c) => (
                <option key={c} value={c}>
                  {CYCLE_LABEL[c]}
                </option>
              ))}
            </select>,
          )}
          {values.cycle === "custom" &&
            labelled(
              "days",
              "Days between renewals",
              <input {...field("days")} type="number" min={1} max={3650} />,
            )}
          <p aria-live="polite" className="text-sm text-slate-600 sm:col-span-2">
            {preview}
          </p>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          {labelled(
            "authority",
            "Issuing authority (optional)",
            <input {...field("authority")} maxLength={200} />,
          )}
          {labelled(
            "reference",
            "Reference number (optional)",
            <input {...field("reference")} maxLength={100} />,
          )}
        </div>

        {labelled(
          "notes",
          "Notes (optional)",
          <textarea {...field("notes")} rows={3} maxLength={5000} />,
        )}

        {save.isError && (
          <p
            role="alert"
            className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-status-expired"
          >
            The item was not saved. {save.error.message}
          </p>
        )}
        <div className="flex justify-end gap-3 pt-2">
          <Link
            to={back}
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
