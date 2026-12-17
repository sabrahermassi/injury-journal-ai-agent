import { useEffect, useRef, useState } from "react";
import Failed from "../journal/Failed";
import DocumentCard from "./DocumentCard";
import { fetchDocuments, uploadDocument, UploadFailed, type SavedDocument, type UploadResult } from "./api";
import "./UploadPage.css";

type Status = "waiting" | "reading" | "saved" | "already" | "refused" | "unknown";
type Upload = { key: number; name: string; status: Status; message: string };

const LABELS: Record<Status, string> = {
  waiting: "Waiting",
  reading: "Reading this PDF… it can take up to 2 minutes",
  saved: "Saved",
  already: "Already saved",
  refused: "Not saved",
  unknown: "Not confirmed", // a timeout or a lost connection: the file may still have been saved
};

// What to tell the user about a PDF that was read. A page with no text (a scan) is saved but can't be searched.
function savedMessage(result: UploadResult): string {
  const searchable = `${result.chunks} sections made searchable.`;
  if (result.blank_pages.length === 0) return searchable;
  const pages = result.blank_pages.length === 1 ? `Page ${result.blank_pages[0]} has` : `Pages ${result.blank_pages.join(", ")} have`;
  return `${searchable} ${pages} no text, so ${result.blank_pages.length === 1 ? "it is" : "they are"} not searchable.`;
}

// Project 4.2, Medical PDFs: choose PDFs, see what happened to each one, and check what was read from the saved ones.
// The page stays mounted while hidden, so an upload still running is not lost when you switch pages.
// `visit` goes up each time the page is shown: the list of documents reloads.
export default function UploadPage({ visit }: { visit: number }) {
  const [uploads, setUploads] = useState<Upload[]>([]);
  const [documents, setDocuments] = useState<SavedDocument[] | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0); // "Try again" adds one
  const busy = uploads.some((upload) => upload.status === "waiting" || upload.status === "reading");
  const nextKey = useRef(0);
  const listVersion = useRef(0); // goes up when a list request starts and when a change is saved: an older list answer is then ignored

  useEffect(() => {
    const mine = ++listVersion.current;
    fetchDocuments()
      .then((found) => {
        if (mine !== listVersion.current) return;
        setDocuments(found);
        setError("");
      })
      .catch(() => {
        if (mine === listVersion.current) setError("Could not load your documents. Are all 3 services running?");
      });
  }, [visit, attempt]);

  function change(key: number, change: Partial<Upload>) {
    setUploads((all) => all.map((upload) => (upload.key === key ? { ...upload, ...change } : upload)));
  }

  // One file at a time: the AI service reads one PDF with the one local model.
  async function uploadAll(files: File[]) {
    const added = files.map((file) => ({ key: nextKey.current++, file }));
    setUploads((all) => [...added.map(({ key, file }) => ({ key, name: file.name, status: "waiting" as Status, message: "" })), ...all]);
    for (const { key, file } of added) {
      change(key, { status: "reading" });
      try {
        const result = await uploadDocument(file);
        change(key, { status: result.created ? "saved" : "already", message: result.created ? savedMessage(result) : "This file was saved before, so nothing was read again." });
        listVersion.current++; // a list request that started before this upload finished must not replace the list
        setDocuments((all) => (all && !all.some((doc) => doc.id === result.document.id) ? [result.document, ...all] : all));
      } catch (failure) {
        const unknown = failure instanceof UploadFailed && failure.unknown;
        change(key, {
          status: unknown ? "unknown" : "refused",
          message: failure instanceof UploadFailed ? failure.message : "Uploading failed. Are all 3 services running?",
        });
      }
    }
    setAttempt((n) => n + 1); // the list from the server is in its own order (newest date first)
  }

  return (
    <main>
      <header className="page-head">
        <h1>Documents</h1>
        <p>Upload medical PDFs: reports, letters, lab results. Each one is read, and you can ask about it on the "Ask your journal" page. Only PDFs with selectable text work: a scan can't be read.</p>
      </header>

      <section className="upload-card">
        <label className={busy ? "file-pick busy" : "file-pick"}>
          <input
            className="file-input"
            type="file"
            accept="application/pdf,.pdf"
            multiple
            disabled={busy}
            onChange={(event) => {
              const files = Array.from(event.target.files ?? []);
              event.target.value = ""; // the same file can be chosen again
              if (files.length > 0) void uploadAll(files);
            }}
          />
          <span className="file-pick-button">{busy ? "Reading…" : "Choose PDFs"}</span>
          <span className="file-pick-hint">Up to 10 MB and 50 pages each</span>
        </label>

        {uploads.length > 0 && (
          <ul className="upload-status" aria-live="polite">
            {uploads.map((upload) => (
              <li key={upload.key} className={`upload-${upload.status}`}>
                <span className="upload-name">{upload.name}</span>
                <span className="upload-state">{LABELS[upload.status]}</span>
                {upload.message && (
                  <span className={upload.status === "refused" ? "upload-message error" : "upload-message"}>{upload.message}</span>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      <h2 className="section-title">Your documents</h2>
      {error && (
        <Failed
          message={error}
          onRetry={() => {
            setError("");
            setAttempt((n) => n + 1);
          }}
        />
      )}
      {documents === null && !error && <p className="loading">Loading your documents…</p>}
      {documents !== null && documents.length === 0 && <p className="empty">No documents yet. Choose a PDF above.</p>}
      {documents !== null && documents.length > 0 && (
        <ul className="doc-list">
          {documents.map((document) => (
            <DocumentCard
              key={document.id}
              document={document}
              onChanged={(fixed) => {
                listVersion.current++; // the corrected card stays: a list request still running must not put the old one back
                setDocuments((all) => all && all.map((doc) => (doc.id === fixed.id ? fixed : doc)));
              }}
            />
          ))}
        </ul>
      )}
    </main>
  );
}
