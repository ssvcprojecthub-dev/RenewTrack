import type { ItemDocument } from "./api";

/** Documents "uploaded" in a dev fixture session, by item id. Lost on reload. */
const uploaded = new Map<string, ItemDocument[]>();

export function listFixtureDocuments(itemId: string): ItemDocument[] {
  return uploaded.get(itemId) ?? [];
}

export function addFixtureDocument(itemId: string, file: File): void {
  const doc: ItemDocument = {
    id: crypto.randomUUID(),
    item_id: itemId,
    original_name: file.name,
    content_type: file.type,
    size_bytes: file.size,
    status: "active",
    uploaded_by: "dev",
    uploaded_by_name: "Sample User",
    created_at: new Date().toISOString(),
  };
  uploaded.set(itemId, [doc, ...listFixtureDocuments(itemId)]);
}

export function deleteFixtureDocument(doc: ItemDocument): void {
  uploaded.set(
    doc.item_id,
    listFixtureDocuments(doc.item_id).filter((d) => d.id !== doc.id),
  );
}
