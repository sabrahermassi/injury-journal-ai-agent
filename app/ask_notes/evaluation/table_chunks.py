"""Keep a table whole, or one chunk per row (parent-child)? A first measurement on the invented PDFs.

Both ways chunk the same readable fake PDFs (12 when this was measured; the three long PDFs 16 to 18 were added later). "whole": a table is one chunk. "rows": each row is a small chunk with the
header row repeated, used for search; the answer is given the whole table (the parent). The three questions that need a
table are asked of both, by vector search only, in memory (no database, no real notes):
q05 (medicines in 06), q07 (a lab value in 03) and q08 (week 20 in the weekly table of 11, which has 38 near-identical sessions).

Only three questions, so this is a first signal, not a verdict. The best search (BM25 + vector + MiniLM) over documents is
built later and the choice is checked again then.

Run once with real models: uv run --env-file .env python -m app.ask_notes.evaluation.table_chunks
"""

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel

from app.ask_notes.pdf_check import PdfRefused, check_pdf
from app.ask_notes.pdf_chunker import PdfChunk, TableMode, chunk_pdf
from app.core.embed import embed_documents, embed_query
from app.core.env import require_env
from app.core.similarity import cosine_similarity

DOCUMENTS = Path("eval/redesign/documents")
RESULTS = Path("eval/redesign/results")
TABLE_QUESTIONS = ("q05", "q07", "q08")  # the questions whose answer sits in a table
MODES: tuple[TableMode, ...] = ("whole", "rows")
TOP = 5  # the number of chunks the model would see


class QuotedPage(BaseModel):
    page: int
    quote: str


class DocumentQuestion(BaseModel):
    id: str
    question: str
    expected_document: str
    expected_pages: list[int]
    expected_quote: str | None = None
    expected_quotes: list[QuotedPage] | None = None  # q08 has one quote per page


def quotes_of(question: DocumentQuestion) -> list[str]:
    if question.expected_quotes:
        return [item.quote for item in question.expected_quotes]
    return [question.expected_quote] if question.expected_quote else []


@dataclass(frozen=True)
class Entry:
    document: str
    chunk: PdfChunk
    context: str  # what the model is shown if this chunk is found: the parent table for a row, else the chunk itself


def entries_of(documents: dict[str, list[PdfChunk]]) -> list[Entry]:
    """Every chunk that is searched. In "rows" mode the parent table is not searched, only shown for its rows."""
    result = []
    for name, chunks in documents.items():
        parents = {chunk.parent_position for chunk in chunks if chunk.parent_position is not None}
        for chunk in chunks:
            if chunk.position in parents:
                continue
            context = chunks[chunk.parent_position].text if chunk.parent_position is not None else chunk.text
            result.append(Entry(name, chunk, context))
    return result


@dataclass(frozen=True)
class Outcome:
    question: str
    rank: int | None  # 1-based place of the first chunk from the right document and page; None if not found at all
    quote_rank: int | None  # 1-based place of the first chunk whose text holds an expected quote: the answer itself
    quotes_found: int  # how many of the expected quotes are in the text the model would see (top 5)
    quotes_expected: int
    context_chars: int  # characters shown to the model for the top 5 (a parent table is shown once)


def normalised(text: str) -> str:
    return " ".join(text.split())


def judge(question: DocumentQuestion, ranking: list[Entry]) -> Outcome:
    rank = next(
        (place for place, entry in enumerate(ranking, start=1) if entry.document == question.expected_document and entry.chunk.page in question.expected_pages),
        None,
    )
    shown = list(dict.fromkeys(normalised(entry.context) for entry in ranking[:TOP]))
    quotes = quotes_of(question)
    found = sum(1 for quote in quotes if any(normalised(quote) in text for text in shown))
    quote_rank = next((place for place, entry in enumerate(ranking, start=1) if any(normalised(quote) in normalised(entry.context) for quote in quotes)), None)
    return Outcome(question.id, rank, quote_rank, found, len(quotes), sum(len(text) for text in shown))


def measure(
    mode: TableMode,
    documents: dict[str, bytes],
    questions: list[DocumentQuestion],
    embed_texts: Callable[[list[str]], list[list[float]]],
    embed_question: Callable[[str], list[float]],
) -> list[Outcome]:
    chunked = {name: chunk_pdf(check_pdf(data).layout, table_mode=mode) for name, data in documents.items()}
    entries = entries_of(chunked)
    vectors = embed_texts([entry.chunk.text for entry in entries])
    outcomes = []
    for question in questions:
        question_vector = embed_question(question.question)
        order = sorted(range(len(entries)), key=lambda i: cosine_similarity(question_vector, vectors[i]), reverse=True)
        outcomes.append(judge(question, [entries[i] for i in order]))
    return outcomes


def readable_documents() -> dict[str, bytes]:
    """The fake PDFs that pass the text check: not the scan, the locked file or the 55-page file."""
    readable = {}
    for path in sorted(DOCUMENTS.glob("*.pdf")):
        try:
            check_pdf(path.read_bytes())
        except PdfRefused:
            continue
        readable[path.name] = path.read_bytes()
    return readable


def main() -> None:
    model = require_env("EMBED_MODEL")
    raw = json.loads((DOCUMENTS / "questions.json").read_text(encoding="utf-8"))["questions"]
    questions = [DocumentQuestion.model_validate(item) for item in raw if item["id"] in TABLE_QUESTIONS]
    documents = readable_documents()
    results: dict[str, list[dict[str, object]]] = {}
    print(f"{len(documents)} readable PDFs, {len(questions)} table questions, embedding model {model}")
    print(f"{'Mode':<7} {'Question':<9} {'Page rank':>9} {'Quote rank':>10} {'Quotes in top 5':>15} {'Chars shown':>12}")
    for mode in MODES:
        outcomes = measure(mode, documents, questions, lambda texts: embed_documents(texts, model), lambda text: embed_query(text, model))
        results[mode] = [asdict(outcome) for outcome in outcomes]
        for outcome in outcomes:
            quotes = f"{outcome.quotes_found}/{outcome.quotes_expected}"
            print(f"{mode:<7} {outcome.question:<9} {outcome.rank or '-':>9} {outcome.quote_rank or '-':>10} {quotes:>15} {outcome.context_chars:>12}")
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"table-chunks-{datetime.now():%Y%m%d-%H%M}.json"
    path.write_text(json.dumps({"model": model, "top": TOP, "results": results}, indent=2), encoding="utf-8")
    print(f"written to {path}")


if __name__ == "__main__":
    main()
