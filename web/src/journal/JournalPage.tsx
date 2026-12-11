import { useEffect, useRef, useState, type FormEvent } from "react";
import Failed from "./Failed";
import NoteList from "./NoteList";
import Timeline from "./Timeline";
import { fetchBodyParts, fetchNotes, type JournalFilters, type JournalNote } from "./api";
import "./JournalPage.css";

// Project 4.1: how you've been feeling (the chart), then search your notes in Postgres, with exact filters (no language model guesses them).
// No results show until you search. No text: newest first. Text: the notes that match it, best first
// (the assistant's search: BM25 + vector, then MiniLM). No text and no filter: a message, no request.
// Writing a note lives on the New entry page.
// The page stays mounted while hidden. `visit` goes up each time it is shown (0 = not shown yet):
// the chart and the dropdown reload, so a note added meanwhile shows up, and the old chart stays on
// screen until the new data arrives.
export default function JournalPage({ visit }: { visit: number }) {
  const [query, setQuery] = useState("");
  const [bodyParts, setBodyParts] = useState<string[]>([]);
  const [bodyPart, setBodyPart] = useState("");
  const [minSeverity, setMinSeverity] = useState(0); // 0 means "any"
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const [notes, setNotes] = useState<JournalNote[] | null>(null); // null = nothing searched yet
  const [loading, setLoading] = useState(false);
  const [searches, setSearches] = useState(0); // each result list starts again at its first rows
  // Two separate errors: a failed dropdown load must not hide or replace the notes.
  const [bodyPartsError, setBodyPartsError] = useState("");
  const [notesError, setNotesError] = useState("");
  const [needsInput, setNeedsInput] = useState(false); // Search pressed with no text and no filter
  const latest = useRef(0); // number of the latest request: an older answer arriving late is ignored
  const latestBodyParts = useRef(0); // the same for the body part list
  const loadedBodyParts = useRef(false); // a list loaded once stays shown if a later refresh fails
  // The search last submitted: "Try again" repeats it.
  const lastSearch = useRef<{ text: string; filters: JournalFilters }>({ text: "", filters: {} });

  // Ask for the notes; only the latest request may change the page.
  function load(text: string, filters: JournalFilters): Promise<void> {
    const thisRequest = ++latest.current;
    return fetchNotes(text, filters)
      .then((found) => {
        if (thisRequest !== latest.current) return;
        setNotes(found);
        setSearches((n) => n + 1);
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
        loadedBodyParts.current = true;
        // a body part that no note has any more can't stay chosen: the dropdown couldn't show it
        setBodyPart((chosen) => (parts.includes(chosen) ? chosen : ""));
        setBodyPartsError("");
      })
      .catch(() => {
        if (thisRequest !== latestBodyParts.current) return;
        // after an earlier load the old list stays: say so, instead of "only Any"
        setBodyPartsError(
          loadedBodyParts.current
            ? "Could not refresh the body parts, so the dropdown may be out of date."
            : 'Could not load the body parts, so the dropdown only has "Any".',
        );
      });
  }

  // Each time the page is shown: reload the chart and the dropdown. The notes wait for a search.
  useEffect(() => {
    if (visit > 0) loadBodyParts();
  }, [visit]);

  // Show the notes for what is typed and the filters that are set (only those are sent).
  function showNotes() {
    const filters: JournalFilters = {};
    if (bodyPart) filters.body_part = bodyPart;
    if (minSeverity > 0) filters.min_severity = minSeverity;
    if (dateFrom) filters.date_from = dateFrom;
    if (dateTo) filters.date_to = dateTo;
    const text = query.trim();
    // Listing every note is the New entry page's job (Latest notes): ask for something to search by.
    setNeedsInput(!text && Object.keys(filters).length === 0);
    if (!text && Object.keys(filters).length === 0) return;
    lastSearch.current = { text, filters };
    repeatSearch();
  }

  // Run the search last submitted again (Try again).
  function repeatSearch() {
    setLoading(true);
    setNotesError("");
    void load(lastSearch.current.text, lastSearch.current.filters);
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    showNotes();
  }

  return (
    <main>
      <header className="page-head">
        <h1>Journal</h1>
        <p>See how you've been feeling, then search your notes. Type something to find the notes about it, best match first, or pick a filter for the newest notes that pass it. Filters are exact.</p>
      </header>

      <Timeline version={visit} />

      <h2 className="section-title">Search your notes</h2>

      <form onSubmit={handleSubmit} className="search">
        <div className="search-row">
          <input
            type="search"
            placeholder="optional, e.g. pain after running"
            value={query}
            maxLength={1000}
            onChange={(event) => setQuery(event.target.value)}
          />
          <button type="submit" disabled={loading}>
            {loading ? "Searching…" : "Search"}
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
      {needsInput && <p className="empty">Type something to search for, or pick a filter.</p>}
      {notesError && <Failed message={notesError} onRetry={repeatSearch} />}

      {loading && notes === null && <p className="loading">Searching your notes…</p>}
      {notes !== null && notes.length === 0 && !notesError && <p className="empty">No notes match this search.</p>}
      {notes !== null && notes.length > 0 && (
        <>
          <p className="result-count">
            {notes.length} {notes.length === 1 ? "note" : "notes"}
            {notes.length === 50 ? " (the first 50)" : ""}
          </p>
          <NoteList key={searches} notes={notes} step={10} />
        </>
      )}
    </main>
  );
}
