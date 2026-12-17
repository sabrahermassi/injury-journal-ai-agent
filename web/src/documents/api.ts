// Project 4.2, Medical PDFs: the shapes the TS API sends back, and the calls the Upload page makes.

export type DocType = "report" | "letter" | "lab_result";

// The 8 fields of a document. null means the PDF does not say.
export type DocumentFields = {
  doc_date: string | null;
  doctor: string | null;
  clinic: string | null;
  diagnosis: string | null;
  medications: string | null;
  follow_ups: string | null;
  body_part: string | null;
  doc_type: DocType | null;
};

export type SavedDocument = DocumentFields & { id: number; title: string; page_count: number };

export type UploadResult = { document: SavedDocument; created: boolean; chunks: number; blank_pages: number[] }; // created: false = already saved; blank_pages: no text, not searchable

// An upload that failed. `message` is the text for the user: the spec's refusal message, or what the TS API said.
// `uncertain`: the PDF may still have been saved: the wait ran out (504), the API lost the AI service (502), the connection failed,
// or the success answer could not be read. Only an explicit refusal means "not saved".
export class UploadFailed extends Error {
  readonly uncertain: boolean;
  constructor(message: string, uncertain = false) {
    super(message);
    this.uncertain = uncertain;
  }
}

const UPLOAD_FALLBACK = "Uploading failed. Are all 3 services running?";

// The TS API answers a refusal as {"detail": {"code", "message"}} and its own failures as {"error"}.
async function failureMessage(response: Response): Promise<string> {
  const body: unknown = await response.json().catch(() => null);
  if (typeof body === "object" && body !== null) {
    const { detail, error } = body as { detail?: { message?: unknown }; error?: unknown };
    if (typeof detail?.message === "string") return detail.message;
    if (typeof error === "string") return error;
  }
  return UPLOAD_FALLBACK;
}

// One PDF. It is read, its fields are extracted and it is saved inside this one request, so it can take up to 2 minutes.
export async function uploadDocument(file: File): Promise<UploadResult> {
  const form = new FormData();
  form.append("file", file);
  let response: Response;
  try {
    response = await fetch("/api/documents", { method: "POST", body: form });
  } catch {
    throw new UploadFailed(UPLOAD_FALLBACK, true);
  }
  if (!response.ok) throw new UploadFailed(await failureMessage(response), response.status === 502 || response.status === 504);
  try {
    return await response.json();
  } catch {
    throw new UploadFailed("The answer could not be read. The file may have been saved: check your documents.", true);
  }
}

export async function fetchDocuments(): Promise<SavedDocument[]> {
  const response = await fetch("/api/documents");
  if (!response.ok) throw new Error("Could not load the documents");
  return (await response.json()).documents;
}

// All 8 fields are sent; null means unknown.
export async function fixDocumentFields(id: number, fields: DocumentFields): Promise<SavedDocument> {
  const response = await fetch(`/api/documents/${id}/fields`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(fields),
  });
  if (!response.ok) throw new Error("Saving the fixes failed");
  return response.json();
}

// The saved PDF, for the browser's own viewer. `#page=N` opens it at that page.
export function documentFileUrl(id: number, page?: number): string {
  return `/api/documents/${id}/file${page ? `#page=${page}` : ""}`;
}

// "2026-04-02" → "Apr 2, 2026" in the browser's language. Read as a local date, so it never shifts a day.
export function shortDate(isoDate: string): string {
  const [year, month, day] = isoDate.split("-").map(Number);
  return new Date(year, month - 1, day).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

export const DOC_TYPE_LABELS: Record<DocType, string> = { report: "Report", letter: "Letter", lab_result: "Lab result" };
