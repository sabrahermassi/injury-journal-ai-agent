import { useEffect, useState } from "react";
import { fetchNote } from "../ask-notes/api";
import { documentFileUrl, shortDate } from "../documents/api";
import Failed from "./Failed";
import { fetchSummary, type InjurySummary, type SummaryDocument, type SummaryNote } from "./api";
import "./SummaryPage.css";

const NOT_RECORDED = "not recorded";

type Entry = { key: string; date: string | null; note?: SummaryNote; document?: SummaryDocument };

// Notes and PDFs of one injury in one list, oldest first, the ones without a date last. Python sends each list in that order.
function entriesOf(injury: InjurySummary): Entry[] {
  const all: Entry[] = [
    ...injury.notes.map((note) => ({ key: `n${note.note_id}`, date: note.note_date, note })),
    ...injury.documents.map((document) => ({ key: `d${document.document_id}`, date: document.doc_date, document })),
  ];
  return all.sort((a, b) => (a.date === null ? 1 : 0) - (b.date === null ? 1 : 0) || (a.date ?? "").localeCompare(b.date ?? ""));
}

function title(bodyPart: string | null): string {
  if (bodyPart === null) return "Body part not recorded";
  return bodyPart.charAt(0).toUpperCase() + bodyPart.slice(1);
}

function Field({ label, value }: { label: string; value: string | null }) {
  return (
    <p className="sum-field">
      <span>{label}</span> {value ?? <em>{NOT_RECORDED}</em>}
    </p>
  );
}

function NoteEntry({ note }: { note: SummaryNote }) {
  const [text, setText] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [open, setOpen] = useState(false);

  function toggle() {
    if (open) {
      setOpen(false);
      return;
    }
    setOpen(true);
    if (text !== null) return;
    fetchNote(note.note_id)
      .then((found) => {
        setText(found.text);
        setError("");
      })
      .catch(() => setError("Could not load this note."));
  }

  return (
    <>
      <p className="sum-line">
        <strong>Note</strong>
        {" · "}pain {note.severity ?? <em>{NOT_RECORDED}</em>}
        {note.side && ` · ${note.side} side`}
        {" · cause: "}
        {note.cause ?? <em>{NOT_RECORDED}</em>}
      </p>
      <button type="button" className="sum-link" onClick={toggle} aria-expanded={open}>
        {open ? "Hide note" : "Show note"}
      </button>
      {open && error && <p className="error">{error}</p>}
      {open && !error && <blockquote className="sum-note">{text ?? "Loading…"}</blockquote>}
    </>
  );
}

function DocumentEntry({ document }: { document: SummaryDocument }) {
  return (
    <>
      <p className="sum-line">
        <strong>PDF</strong>
        {" · "}
        {document.title}
        {document.side && ` · ${document.side} side`}
      </p>
      <Field label="Doctor" value={document.doctor} />
      <Field label="Diagnosis" value={document.diagnosis} />
      <Field label="Medications" value={document.medications} />
      <Field label="Follow-ups" value={document.follow_ups} />
      <a className="sum-link" href={documentFileUrl(document.document_id)} target="_blank" rel="noopener noreferrer">
        Open PDF
      </a>
    </>
  );
}

function InjuryCard({ injury }: { injury: InjurySummary }) {
  const range =
    injury.first_date && injury.last_date
      ? injury.first_date === injury.last_date
        ? shortDate(injury.first_date)
        : `${shortDate(injury.first_date)} to ${shortDate(injury.last_date)}`
      : null;
  return (
    <section className="sum-card">
      <h2>{title(injury.body_part)}</h2>
      <p className="sum-facts">
        {range ?? <em>No dates recorded</em>}
        {" · "}
        {injury.note_count} {injury.note_count === 1 ? "note" : "notes"}
        {" · "}
        {injury.documents.length} {injury.documents.length === 1 ? "PDF" : "PDFs"}
        {" · highest pain "}
        {injury.highest_severity ?? <em>{NOT_RECORDED}</em>}
        {" · latest pain "}
        {injury.latest_severity ?? <em>{NOT_RECORDED}</em>}
      </p>
      {injury.pain_change && <p className="sum-trend">{injury.pain_change.text}</p>}
      <ol className="sum-entries">
        {entriesOf(injury).map((entry) => (
          <li key={entry.key}>
            <span className="sum-date">{entry.date ? shortDate(entry.date) : "No date"}</span>
            <div>
              {entry.note && <NoteEntry note={entry.note} />}
              {entry.document && <DocumentEntry document={entry.document} />}
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}

// The doctor summary: for each injury, its notes and PDFs by date, with numbers worked out by plain code. No language model.
// `visit` goes up each time the page is shown: the summary reloads.
export default function SummaryPage({ visit }: { visit: number }) {
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [injuries, setInjuries] = useState<InjurySummary[] | null>(null);
  const [error, setError] = useState("");
  const [shownFor, setShownFor] = useState(""); // the range the cards on screen were loaded for
  const [attempt, setAttempt] = useState(0); // "Try again" adds one
  const backwards = dateFrom !== "" && dateTo !== "" && dateFrom > dateTo;

  useEffect(() => {
    if (visit === 0 || backwards) return; // not shown yet, or a range that can't be read
    let current = true; // false once a newer request started: a late, older answer is ignored
    fetchSummary(dateFrom, dateTo)
      .then((found) => {
        if (!current) return;
        setInjuries(found);
        setShownFor(`${dateFrom}|${dateTo}`);
        setError("");
      })
      .catch((failure: Error) => {
        if (current) setError(failure.message);
      });
    return () => {
      current = false;
    };
  }, [visit, dateFrom, dateTo, backwards, attempt]);

  return (
    <main className="summary">
      <header className="page-head">
        <h1>Doctor summary</h1>
        <p>
          Your injuries at a glance, to show at a visit. Every line comes from your saved notes and PDFs, and the numbers are
          worked out by plain code, not by an AI.
        </p>
      </header>

      <div className="filters summary-filters">
        <label>
          From
          <input type="date" value={dateFrom} onChange={(event) => setDateFrom(event.target.value)} />
        </label>
        <label>
          To
          <input type="date" value={dateTo} onChange={(event) => setDateTo(event.target.value)} />
        </label>
        <button type="button" className="summary-print" onClick={() => window.print()}>
          Print
        </button>
      </div>
      {(dateFrom || dateTo) && <p className="sum-hint">Notes and PDFs without a date are left out when you pick dates.</p>}

      {injuries !== null && !error && !backwards && shownFor !== `${dateFrom}|${dateTo}` && <p className="loading">Updating…</p>}
      {backwards && <p className="error">"From" is after "To". Change one of the dates.</p>}
      {error && <Failed message={error} onRetry={() => setAttempt((n) => n + 1)} />}
      {!error && !backwards && injuries === null && visit > 0 && <p className="loading">Loading your summary…</p>}
      {!error && !backwards && injuries !== null && injuries.length === 0 && (
        <p className="empty">No notes or PDFs {dateFrom || dateTo ? "in this range" : "yet"}.</p>
      )}
      {!backwards && injuries?.map((injury) => <InjuryCard key={injury.body_part ?? "__unnamed"} injury={injury} />)}
    </main>
  );
}
