-- Project 4 step 9: the only thing the askDatabase tool can read.
-- A view of the demo user's notes: no other user's rows, no chunks, no vectors, no other table.
-- security_barrier: a function in the reader's WHERE can't see rows the view filters out.
-- The read-only role and its grant are made in setup_db.py (its password comes from .env).
CREATE OR REPLACE VIEW journal WITH (security_barrier) AS
SELECT id, note_date, body_part, injury, cause, severity, text
FROM notes
WHERE user_id = 'demo';
