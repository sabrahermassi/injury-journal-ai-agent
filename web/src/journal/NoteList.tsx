import { useState } from "react";
import type { JournalNote } from "./api";

// Project 4.1: notes as rows (date, body part, text, severity). Only `step` rows at first;
// "Show more" adds the next ones, so a long journal never fills the page.
export default function NoteList({ notes, step }: { notes: JournalNote[]; step: number }) {
  const [shown, setShown] = useState(step);
  const visible = notes.slice(0, shown);
  return (
    <>
      <ul className="results">
        {visible.map((note) => (
          <li key={note.id}>
            <span className="when">{note.note_date ? shortDate(note.note_date) : "No date"}</span>
            <div className="what">
              <span className="part">{note.body_part ?? "Body part unknown"}</span>
              <p className="note-text">{note.text}</p>
            </div>
            <div className="tags">
              <span className="pill">{note.severity === null ? "severity ?" : `${note.severity} / 10`}</span>
              {note.score !== null && (
                <span className="score" title="How well the note matches the text typed (higher = closer)">
                  {note.score.toFixed(1)}
                </span>
              )}
            </div>
          </li>
        ))}
      </ul>
      {notes.length > shown && (
        <button type="button" className="secondary show-more" onClick={() => setShown((n) => n + step)}>
          Show more ({notes.length - shown} left)
        </button>
      )}
    </>
  );
}

// "2026-04-02" → "Apr 2, 2026" in the browser's language. Read as a local date, so it never shifts a day.
function shortDate(isoDate: string): string {
  const [year, month, day] = isoDate.split("-").map(Number);
  return new Date(year, month - 1, day).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}
