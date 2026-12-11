"""Answer a question from the notes, with quotes that plain code checks word for word."""

import logging
from datetime import date

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.ask_notes.best_search import best_search
from app.ask_notes.input_check import Scope, check_question, scope_message
from app.ask_notes.retrieve import RetrievedChunk, retrieve
from app.core import query_log
from app.core.llm import chat
from app.semantic_search.search import SearchFilters

logger = logging.getLogger(__name__)

REFUSAL = "I couldn't find a reliable answer in your notes."
NOT_FOUND = "I could not find that in your notes."

# Cosine similarity for "the notes clearly talk about this" (vector search). It no longer filters the
# chunks we answer from (Project 3's search does that, see best_search.py); it only overrules an
# "out of scope" label, and the agent's searchNotes tool still lists notes above it.
# Chosen with app/ask_notes/evaluation/not_found.py.
MIN_SCORE = 0.65

SYSTEM = """You answer questions about the user's own injury notes.
Use ONLY the numbered note passages you are given. Never use outside knowledge. Never guess.
If the passages do not answer the question, return exactly: {"found": false, "answer": "", "quotes": []}
Otherwise return JSON: {"found": true, "quotes": [{"chunkId": 1, "text": "..."}], "answer": "..."}
- quotes: FIRST, copy the exact sentences that answer the question, word for word, with the passage number as chunkId.
- answer: THEN answer in one full sentence that says the same thing as the quotes. Never just "yes" or "no".
If a quote says something did NOT happen, the answer must say it did not happen.
Every quote must appear exactly in its passage."""


class Quote(BaseModel):
    """One quote the model says it used. chunkId is the passage number in the prompt (1, 2, 3...)."""

    model_config = ConfigDict(populate_by_name=True)

    chunk_id: int = Field(alias="chunkId")
    text: str = Field(min_length=5)


class ModelAnswer(BaseModel):
    """The shape the model must return. Pydantic rejects anything else."""

    found: bool = True  # False = the model says the passages don't answer the question
    answer: str = ""
    quotes: list[Quote] = []

    @model_validator(mode="after")
    def found_needs_answer_and_quotes(self) -> "ModelAnswer":
        if self.found and (not self.answer.strip() or not self.quotes):
            raise ValueError("when found is true, give an answer and at least one quote")
        return self


class Citation(BaseModel):
    """A checked quote, with where it comes from, so the UI can show and highlight it."""

    note_id: int
    chunk_id: int
    start: int  # where the quote is in the note's text (the whole chunk if it can't be pinned down)
    end: int
    quote: str
    note_date: date | None = None  # the note's date, so "When was that?" can be answered from memory


class AskResult(BaseModel):
    answer: str
    citations: list[Citation]
    refused: bool  # True when no checked answer could be given
    scope: Scope = "in_scope"  # out_of_scope and urgent questions are never searched


def normalize(text: str) -> str:
    """Collapse runs of spaces and line breaks into one space, so line breaks don't break a match."""
    return " ".join(text.split())


# Core function: the check that makes answers trustworthy. Plain code, no AI.
def find_bad_quotes(quotes: list[Quote], chunks: list[RetrievedChunk]) -> list[Quote]:
    """Quotes that are NOT word for word in the passage they point to (or point to no passage)."""
    bad = []
    for quote in quotes:
        text = normalize(quote.text)
        if len(text) < 5:
            bad.append(quote)  # empty or almost empty after removing spaces: quotes nothing
        elif not 1 <= quote.chunk_id <= len(chunks):
            bad.append(quote)  # points to a passage that doesn't exist
        elif text not in normalize(chunks[quote.chunk_id - 1].text):
            bad.append(quote)  # the words are not in that passage
    return bad


def build_messages(question: str, chunks: list[RetrievedChunk]) -> list[dict[str, str]]:
    """The system rules, then the numbered passages and the question last."""
    passages = "\n\n".join(f"[{number}] {chunk.text}" for number, chunk in enumerate(chunks, start=1))
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"Passages:\n\n{passages}\n\nQuestion: {question}"},
    ]


def search_chunks(
    question: str, embed_model: str, filters: SearchFilters | None, top_k: int, user_id: str
) -> list[RetrievedChunk]:
    """The chunks to answer from: Project 3's search, top_k, no score cutoff.

    "Not in the notes" is now the model's call (found: false), and every quote is still checked word for
    word, so a weak chunk can't turn into a made-up answer. The query log gets every chunk id and score.
    """
    with query_log.timed("retrieval_ms"):
        chunks = best_search(question, embed_model, filters, top_k, user_id)
    trace = query_log.current()
    if trace is not None:
        trace.chunk_ids = [c.chunk_id for c in chunks]
        trace.scores = [c.score for c in chunks]
        trace.dropped_by_threshold = 0  # no cutoff since Project 4.1
    return chunks


def notes_talk_about(question: str, embed_model: str, filters: SearchFilters | None, user_id: str) -> bool:
    """True if a chunk is close in meaning (cosine at least MIN_SCORE): the notes clearly talk about it."""
    return any(c.score >= MIN_SCORE for c in retrieve(question, embed_model, filters, 1, user_id))


def scoped_chunks(
    question: str, embed_model: str, filters: SearchFilters | None, top_k: int, user_id: str
) -> tuple[Scope, list[RetrievedChunk]]:
    """The input check, then the search. Returns the final scope and the chunks to answer from.

    Urgent: stop at once, no search. Out of scope: check the notes anyway, because the small model often
    calls real note questions "out of scope" ("What was my 10 km time?"). If the notes clearly talk about
    it, the question is in scope after all.
    """
    scope = check_question(question)
    if scope == "out_of_scope" and notes_talk_about(question, embed_model, filters, user_id):
        scope = "in_scope"
    trace = query_log.current()
    if trace is not None:
        trace.scope = scope
    if scope != "in_scope":
        return scope, []
    return scope, search_chunks(question, embed_model, filters, top_k, user_id)


def make_citations(quotes: list[Quote], chunks: list[RetrievedChunk]) -> list[Citation]:
    """Checked quotes with their place in the note, so the page can highlight exactly the quoted words."""
    citations = []
    for q in quotes:
        chunk = chunks[q.chunk_id - 1]
        found_at = chunk.text.find(q.text)
        if found_at >= 0:  # exact match: highlight just the quote
            start, end = chunk.start + found_at, chunk.start + found_at + len(q.text)
        else:  # matched only after normalizing spaces: highlight the whole chunk
            start, end = chunk.start, chunk.end
        citations.append(Citation(note_id=chunk.note_id, chunk_id=chunk.chunk_id, start=start, end=end, quote=q.text,
                                  note_date=chunk.note_date))
    return citations


def log_result(result: AskResult, quote_check: query_log.QuoteCheck | None = None) -> AskResult:
    """Record how the question ended in the query log (if one is active), then return the result unchanged."""
    trace = query_log.current()
    if trace is not None:
        trace.quote_check = quote_check
        if not result.refused:
            trace.outcome = "answered"
        elif result.answer == NOT_FOUND:
            trace.outcome = "not_found"
        else:
            trace.outcome = "refused"
    return result


def forget_last_call() -> None:
    """Clear what an earlier ask() in the same trace recorded, so the row describes this call alone.

    The agent can call askNotes twice in one question. Without this, an urgent second call (no search)
    would keep the first call's chunks. Tokens and timings stay: they add up over the whole question.
    """
    trace = query_log.current()
    if trace is not None:
        trace.scope, trace.chunk_ids, trace.scores = None, [], []
        trace.dropped_by_threshold = trace.quote_check = trace.outcome = None


def ask(
    question: str,
    embed_model: str,
    filters: SearchFilters | None = None,
    top_k: int = 5,
    user_id: str = "demo",
) -> AskResult:
    """Check the question, retrieve passages, ask the model, check every quote. Retry once, then refuse."""
    forget_last_call()
    scope, chunks = scoped_chunks(question, embed_model, filters, top_k, user_id)
    if scope != "in_scope":
        return log_result(AskResult(answer=scope_message(scope), citations=[], refused=True, scope=scope))
    if not chunks:
        return log_result(AskResult(answer=NOT_FOUND, citations=[], refused=True))
    return answer_from_chunks(question, chunks)


def answer_from_chunks(question: str, chunks: list[RetrievedChunk]) -> AskResult:
    """Ask the model to answer from these chunks, check every quote. Retry once, then refuse.

    Its own function so Project 3 can answer from the chunks of any search mode and judge the answers.
    """
    messages = build_messages(question, chunks)
    for attempt in (1, 2):
        with query_log.timed("generation_ms"):
            raw = chat(messages)
        try:
            result = ModelAnswer.model_validate_json(raw)
        except ValidationError as error:
            problem = f"Your reply was not valid JSON in the required shape: {error.errors()[0]['msg']}."
        else:
            # Layer 2, the instruction: the model is allowed to say the passages don't answer.
            if not result.found:
                return log_result(AskResult(answer=NOT_FOUND, citations=[], refused=True))
            bad = find_bad_quotes(result.quotes, chunks)
            if not bad:
                citations = make_citations(result.quotes, chunks)
                answered = AskResult(answer=result.answer, citations=citations, refused=False)
                return log_result(answered, "passed" if attempt == 1 else "retried")
            problem = "These quotes are not word for word in their passage: " + "; ".join(
                f'[{q.chunk_id}] "{q.text}"' for q in bad
            )
        logger.warning("answer attempt %s rejected", attempt)  # never log the question or note text
        messages = messages + [
            {"role": "assistant", "content": raw},
            {"role": "user", "content": f"{problem} Fix it: copy quotes exactly from the passages. Return JSON only."},
        ]
    return log_result(AskResult(answer=REFUSAL, citations=[], refused=True), "failed")
