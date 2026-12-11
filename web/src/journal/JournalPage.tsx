import { useEffect, useRef, useState, type FormEvent } from "react";
import AddNote from "./AddNote";
import Failed from "./Failed";
import Timeline from "./Timeline";
import { fetchBodyParts, fetchNotes, type JournalFilters, type JournalNote } from "./api";
import "./JournalPage.css";

// Project 4.1: your notes from Postgres, with exact filters (no language model guesses them).
// No text: newest first. Text: ranked by meaning with the embedding model.
export default function JournalPage() {
  const [query, setQuery] = useState("");
  const [bodyParts, setBodyParts] = useState<string[]>([]);
  const [bodyPart, setBodyPart] = useState("");
  const [minSeverity, setMinSeverity] = useState(0); // 0 means "any"
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const [notes, setNotes] = useState<JournalNote[] | null>(null); // null = still loading the first time
  const [loading, setLoading] = useState(true); // the newest notes load as soon as the page opens
  // Two separate errors: a failed dropdown load must not hide or replace the notes.
  const [bodyPartsError, setBodyPartsError] = useState("");
  const [notesError, setNotesError] = useState("");
  const [filtered, setFiltered] = useState(false); // the list on screen came from text or a filter
  const [version, setVersion] = useState(0); // goes up when a note is added or fixed: the timeline reloads
  const latest = useRef(0); // number of the latest request: an older answer arriving late is ignored
  const latestBodyParts = useRef(0); // the same for the body part list
  // The search last submitted. A refresh after a save repeats it, even from an older render's callback.
  const lastSearch = useRef<{ text: string; filters: JournalFilters }>({ text: "", filters: {} });

  // Ask for the notes; only the latest request may change the page.
  function load(text: string, filters: JournalFilters): Promise<void> {
    const thisRequest = ++latest.current;
    return fetchNotes(text, filters)
      .then((found) => {
        if (thisRequest !== latest.current) return;
        setNotes(found);
        setFiltered(text !== "" || Object.keys(filters).length > 0);
      })
      .catch(() => {
        if (thisRequest === latest.current) setNotesError("Loading the notes failed. Are all 3 services running?");
      })
      .finally(() => {
        if (thisRequest === latest.current) setLoading(false);
      });
  }

  function loadBodyParts() {
    const thisRequest = ++latestBodyParts.current;
    fetchBodyParts()
      .then((parts) => {
        if (thisRequest !== latestBodyParts.current) return;
        setBodyParts(parts);
        setBodyPartsError("");
      })
      .catch(() => {
        if (thisRequest === latestBodyParts.current)
          setBodyPartsError('Could not load the body parts, so the dropdown only has "Any".');
      });
  }

  // When the page opens: fill the dropdown, and show the newest notes.
  useEffect(() => {
    loadBodyParts();
    void load("", {});
  }, []);

  // Show the notes for what is typed and the filters that are set (only those are sent).
  function showNotes() {
    const filters: JournalFilters = {};
    if (bodyPart) filters.body_part = bodyPart;
    if (minSeverity > 0) filters.min_severity = minSeverity;
    if (dateFrom) filters.date_from = dateFrom;
    if (dateTo) filters.date_to = dateTo;
    lastSearch.current = { text: query.trim(), filters };
    repeatSearch();
  }

  // Run the search last submitted again (Try again, or the list changed).
  function repeatSearch() {
    setLoading(true);
    setNotesError("");
    void load(lastSearch.current.text, lastSearch.current.filters);
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    showNotes();
  }

  // A note was added or its fields fixed: a new body part can appear, and the list changes.
  function handleChanged() {
    setVersion((v) => v + 1);
    loadBodyParts();
    repeatSearch();
  }

  return (
    <main>
      <h1>Journal</h1>
      <p className="subtitle">
        Your notes, newest first. Filters are exact; type something to rank the notes by meaning.
      </p>

      <AddNote onChanged={handleChanged} />
      <Timeline version={version} />

      <form onSubmit={handleSubmit}>
        <div className="search-row">
          <input
            type="search"
            placeholder="optional, e.g. pain after running"
            value={query}
            maxLength={1000}
            onChange={(event) => setQuery(event.target.value)}
          />
          <button type="submit" disabled={loading}>
            {loading ? "Loading…" : "Show notes"}
          </button>
        </div>

        <div className="filters">
          <label>
            Body part
            <select value={bodyPart} onChange={(event) => setBodyPart(event.target.value)}>
              <option value="">Any</option>
              {bodyParts.map((part) => (
                <option key={part} value={part}>
                  {part}
                </option>
              ))}
            </select>
          </label>

          <label>
            Min severity: {minSeverity === 0 ? "any" : minSeverity}
            <input
              type="range"
              min={0}
              max={10}
              value={minSeverity}
              onChange={(event) => setMinSeverity(Number(event.target.value))}
            />
          </label>

          <label>
            From
            <input type="date" value={dateFrom} onChange={(event) => setDateFrom(event.target.value)} />
          </label>

          <label>
            To
            <input type="date" value={dateTo} onChange={(event) => setDateTo(event.target.value)} />
          </label>
        </div>
      </form>

      {bodyPartsError && <Failed message={bodyPartsError} onRetry={loadBodyParts} />}
      {notesError && <Failed message={notesError} onRetry={repeatSearch} />}

      {notes === null && loading && <p className="loading">Loading your notes…</p>}
      {notes !== null && notes.length === 0 && !notesError && (
        <p className="empty">{filtered ? "No notes match these filters." : "No notes yet. Add your first one above."}</p>
      )}

      <ul className="results">
        {notes?.map((note) => (
          <li key={note.id}>
            <div className="result-top">
              <p className="note-text">{note.text}</p>
              {note.score !== null && <span className="score">{note.score.toFixed(2)}</span>}
            </div>
            <dl className="fields">
              <Field label="Date" value={note.note_date} />
              <Field label="Body part" value={note.body_part} />
              <Field label="Severity" value={note.severity} />
            </dl>
          </li>
        ))}
      </ul>
    </main>
  );
}

function Field({ label, value }: { label: string; value: string | number | null }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value ?? "—"}</dd>
    </div>
  );
}
