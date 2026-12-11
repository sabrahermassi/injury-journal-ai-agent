import { useState, type FormEvent } from "react";
import { fetchNote } from "../ask-notes/api";
import { fixFields, saveNote, type NoteFields } from "./api";

// Project 4.1: type a new note and save it. The fields the model read are shown to confirm or fix,
// because a wrong field otherwise ends up silently in the filters, counts and timeline.
export default function AddNote({ onChanged }: { onChanged: () => void }) {
  const [text, setText] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  // The note just saved, with its fields as the form shows them (strings: "" = unknown).
  const [saved, setSaved] = useState<{ id: number; created: boolean } | null>(
    null,
  );
  const [bodyPart, setBodyPart] = useState("");
  const [severity, setSeverity] = useState("");
  const [noteDate, setNoteDate] = useState("");
  const [message, setMessage] = useState("");

  function handleSave(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setMessage("");
    saveNote(text)
      .then((result) =>
        fetchNote(result.note_id).then((note) => ({ result, note })),
      )
      .then(({ result, note }) => {
        setSaved({ id: note.id, created: result.created });
        setBodyPart(note.body_part ?? "");
        setSeverity(note.severity === null ? "" : String(note.severity));
        setNoteDate(note.note_date ?? "");
        setText("");
        onChanged();
      })
      .catch(() =>
        setError("Saving the note failed. Are all 3 services running?"),
      )
      .finally(() => setSaving(false));
  }

  function handleFix() {
    if (saved === null) return;
    const fields: NoteFields = {
      body_part: bodyPart.trim() || null,
      severity: severity ? Number(severity) : null,
      note_date: noteDate || null,
    };
    setSaving(true);
    setError("");
    fixFields(saved.id, fields)
      .then(() => {
        setSaved(null);
        setMessage("Fixes saved.");
        onChanged();
      })
      .catch(() =>
        setError("Saving the fixes failed. Check the fields and try again."),
      )
      .finally(() => setSaving(false));
  }

  return (
    <section className="add-note">
      <h2>Add a note</h2>
      <form onSubmit={handleSave}>
        <textarea
          rows={3}
          placeholder="e.g. Left knee sore after a 5k run, about 4/10."
          value={text}
          maxLength={20000}
          onChange={(event) => setText(event.target.value)}
        />
        <button type="submit" disabled={saving || text.trim() === ""}>
          {saving && saved === null
            ? "Saving… reading the fields"
            : "Save note"}
        </button>
      </form>

      {error && <p className="error">{error}</p>}
      {message && <p className="saved-message">{message}</p>}

      {saved !== null && (
        <div className="confirm">
          <p>
            {saved.created ? "Saved." : "This note was already saved."} Are
            these fields right? Fix any that are wrong; leave one empty if it
            isn't known.
          </p>
          <div className="filters">
            <label>
              Body part
              <input
                value={bodyPart}
                maxLength={100}
                onChange={(event) => setBodyPart(event.target.value)}
              />
            </label>
            <label>
              Severity
              <select
                value={severity}
                onChange={(event) => setSeverity(event.target.value)}
              >
                <option value="">Unknown</option>
                {Array.from({ length: 10 }, (_, i) => String(i + 1)).map(
                  (level) => (
                    <option key={level} value={level}>
                      {level}
                    </option>
                  ),
                )}
              </select>
            </label>
            <label>
              Date
              <input
                type="date"
                value={noteDate}
                onChange={(event) => setNoteDate(event.target.value)}
              />
            </label>
          </div>
          <div className="confirm-buttons">
            <button
              type="button"
              className="secondary"
              disabled={saving}
              onClick={() => setSaved(null)}
            >
              Looks right
            </button>
            <button type="button" disabled={saving} onClick={handleFix}>
              {saving ? "Saving…" : "Save fixes"}
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
