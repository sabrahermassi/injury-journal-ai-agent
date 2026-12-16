"""Does a header in front of a chunk help the search find it? ("Report 2024-03-12 | Dr. X | Findings", see pdf_prefix.py.)

Three variants cut the same readable fake PDFs the same way (the chosen size, no overlap) and search them with the questions
that have an answer (eval/redesign/documents/questions.json):

- none: the chunk text alone (what the chunk-size test used).
- spec: type and date | doctor | section title, the example in the spec.
- spec + body part: the same with the body part before the section title.

The header is built from the hand-written fields (eval/redesign/documents/fields.json), so this test measures the header and not
the reading of the fields (measured in "Fields, measured"). Vector search only, in memory, with nomic-embed-text: no database
and no real notes. A chunk is relevant when it comes from the expected document and holds an expected quote (spaces ignored);
the quote is checked on the chunk's own text, never on the header.

Winner, fixed before the run (the same rule as the chunk-size test): most questions with a relevant chunk in the top 5, then the
higher MRR@5, then fewer characters shown to the answering model. A tie keeps the first variant in the list, so a header must
earn its place.

Run once with real models: uv run --env-file .env python -m app.ask_notes.evaluation.pdf_prefix
"""

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from functools import partial

from app.ask_notes.evaluation.chunk_size import answerable_questions, caching, score
from app.ask_notes.evaluation.table_chunks import DOCUMENTS, RESULTS, TOP, DocumentQuestion, readable_documents
from app.ask_notes.pdf_check import check_pdf
from app.ask_notes.pdf_chunker import MAX_CHARS, OVERLAP, PdfChunk, chunk_pdf
from app.ask_notes.pdf_fields import DocumentFields
from app.ask_notes.pdf_layout import Item
from app.ask_notes.pdf_prefix import texts_to_embed
from app.core.embed import embed_documents, embed_query
from app.core.similarity import cosine_similarity
from app.rag_evals.metrics import summarize

MODEL = "nomic-embed-text"


@dataclass(frozen=True)
class Variant:
    label: str
    header: bool  # False: the chunk text alone
    with_body_part: bool = False


VARIANTS = (
    Variant("none", header=False),
    Variant("type, date | doctor | section", header=True),
    Variant("type, date | doctor | body part | section", header=True, with_body_part=True),
)


@dataclass(frozen=True)
class Row:
    variant: str
    chunks: int
    hit: float  # hit@5: the share of questions with a relevant chunk in the top 5
    recall: float
    mrr: float
    chars_shown: float  # characters of the top 5 (chunk text only, no header), averaged over the questions
    ranks: dict[str, int | None]  # per question: place of the first relevant chunk, None if none


def load_fields() -> dict[str, DocumentFields]:
    raw = json.loads((DOCUMENTS / "fields.json").read_text(encoding="utf-8"))["documents"]
    return {name: DocumentFields.model_validate(item["fields"]) for name, item in raw.items()}


def measure(
    variant: Variant,
    layouts: dict[str, list[Item]],
    fields: dict[str, DocumentFields],
    questions: list[DocumentQuestion],
    embed_texts: Callable[[list[str]], list[list[float]]],
    embed_question: Callable[[str], list[float]],
) -> Row:
    chunks: list[tuple[str, PdfChunk]] = []
    texts: list[str] = []
    for name, layout in layouts.items():
        own = chunk_pdf(layout, max_chars=MAX_CHARS, overlap=OVERLAP)
        chunks += [(name, chunk) for chunk in own]
        texts += texts_to_embed(fields[name], own, variant.with_body_part) if variant.header else [chunk.text for chunk in own]
    vectors = embed_texts(texts)
    cases, shown, ranks = [], [], {}
    for question in questions:
        question_vector = embed_question(question.question)
        order = sorted(range(len(chunks)), key=lambda i: cosine_similarity(question_vector, vectors[i]), reverse=True)
        case, first, characters = score(question, [chunks[i] for i in order])
        cases.append(case)
        shown.append(characters)
        ranks[question.id] = first
    summary = summarize(cases)
    return Row(variant.label, len(chunks), summary.hit_rate, summary.recall, summary.mrr, sum(shown) / len(shown), ranks)


def ranking_key(row: Row) -> tuple[float, float, float]:
    """Smaller is better: more hits, then a higher MRR, then fewer characters shown."""
    return (-round(row.hit, 6), -round(row.mrr, 6), round(row.chars_shown, 6))


def winner(rows: list[Row]) -> Row:
    """The best row. On a tie the first one in the list wins, so a header must beat "none" to be used."""
    return min(rows, key=ranking_key)


def print_table(rows: list[Row]) -> None:
    print(f"{'Header':<42} {'Chunks':>6} {'Hit@5':>6} {'Recall':>6} {'MRR@5':>6} {'Shown':>6}")
    for row in rows:
        print(f"{row.variant:<42} {row.chunks:>6} {row.hit:>6.2f} {row.recall:>6.2f} {row.mrr:>6.3f} {row.chars_shown:>6.0f}")


def main() -> None:
    raw = json.loads((DOCUMENTS / "questions.json").read_text(encoding="utf-8"))["questions"]
    questions = answerable_questions(raw)
    layouts = {name: check_pdf(data).layout for name, data in readable_documents().items()}
    fields = load_fields()
    print(f"{len(layouts)} readable PDFs, {len(questions)} answerable questions, top {TOP}, {MODEL}, {MAX_CHARS} characters")
    embed = caching(partial(embed_documents, model=MODEL))
    embed_question = partial(embed_query, model=MODEL)
    rows = [measure(variant, layouts, fields, questions, embed, embed_question) for variant in VARIANTS]
    print_table(rows)
    best = winner(rows)
    print("winner:", best.variant)
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"pdf-prefix-{datetime.now():%Y%m%d-%H%M}.json"
    payload = {"top": TOP, "model": MODEL, "max_chars": MAX_CHARS, "questions": [q.id for q in questions], "winner": best.variant, "rows": [asdict(row) for row in rows]}
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"written to {path}")


if __name__ == "__main__":
    main()
