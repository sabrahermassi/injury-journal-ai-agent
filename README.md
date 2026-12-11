# Injury Journal AI Agent

An AI agent that searches, answers and acts on personal injury records. It turns messy notes into structured data, answers questions with citations verified word for word, refuses when the notes don't hold the answer, and takes actions through tools with human approval for every change. Built in projects, each adding one capability on top of the last.

## The whole app

```mermaid
flowchart TB
    UI["React UI"]
    API["TS API"]

    subgraph P4["P4 Assistant"]
        P4U["Urgent check"]
        P4R["Router"]
        P4A["Tool loop"]
        P4B["Memory"]
        P4C["Text-to-SQL"]
        P4D["Confirm writes"]
        P4E["Answer check"]
        P4M["MCP server"]
        P4U --> P4R
        P4R -->|unsure| P4A
        P4A --> P4B
        P4A --> P4C
        P4A --> P4D
        P4A --> P4E
    end

    subgraph P2["P2 Ask Notes"]
        P2A["Chunk notes"]
        P2B["pgvector"]
        P2C["Retrieve"]
        P2D["Cited answer"]
        P2A --> P2B
        P2B --> P2C
    end

    subgraph P3["P3 RAG Evals"]
        P3G["Golden set"]
        subgraph FUSE["Fuse 70/30"]
            P3K["BM25"]
            P3V["Vector"]
        end
        subgraph RERANK["Rerank"]
            P3M["MiniLM model"]
        end
        subgraph SCORES["Scores"]
            P3H["Hit rate@5"]
            P3R["MRR"]
            P3C["Recall"]
        end
        subgraph JUDGE["Judge"]
            P3J["LLM judge"]
        end
        P3L["Query log"]
        P3G --> FUSE
        FUSE --> RERANK
        RERANK --> SCORES
        RERANK --> JUDGE
    end

    subgraph P1["P1 Fields"]
        P1A["Extract fields"]
        P1F["Filters"]
    end

    subgraph OL["Ollama"]
        OQ["qwen2.5:3b"]
        OE["nomic-embed"]
    end

    J["Journal"]
    DB["Postgres"]
    CD["Claude Desktop"]

    UI --> API
    API --> P4U
    API --> J
    CD --> P4M
    P4R -->|clear| P2
    P4A -->|tools| P2
    RERANK -->|askNotes| P2D
    P2C -->|searchNotes| P4A
    P1A --> P2A
    P1F --> P2C
    P4 -->|one row| P3L
    P4A --> OQ
    P2D --> OQ
    P1A --> OQ
    P3J --> OQ
    P2A -->|vectors| OE
    J --> DB
    P2 --> DB
    P4 --> DB
```

- **React UI → TS API**: the only public entry. The TS API checks every request and calls the Python AI service. The web app has three pages: **AI Assistant** for questions, **New entry** to write a note and check its fields, and the **Journal** to see the pain chart and search your notes.
- **Urgent check** runs first on every assistant question, before the router and the agent: plain code, no model. A possible emergency ("chest pain", "can't breathe", "suicidal") gets a fixed message telling you to call your local emergency number, and nothing else runs ([how it decides](docs/ask-notes/README.md#the-input-check)).
- **P4 Assistant** is what you talk to. With `ASSISTANT_ROUTER=hybrid`, a router sends clear search or ask questions straight to searchNotes or askNotes (no chat-model call to choose: only the question's embedding, from the Ollama embedding model); the tool loop handles everything else. Its tools are searchNotes, askNotes, read-only SQL, a calculator, a clarifying question, and saves that need your Confirm. Every answer the model writes is checked in code; a direct route returns the tool's output as is. The answer streams as it is written and is cleared if the check fails.
- **MCP server**: Claude Desktop can use the three read tools on your Mac. It can't save anything. Its results, note quotes included, go to Anthropic's model; the web app stays local.
- **P2 Ask Notes** stores notes as chunks with vectors in Postgres. askNotes answers with quotes checked word for word, from **P3's search** (weighted fusion of BM25 and vector, then a MiniLM reranker, [best_search.py](app/ask_notes/best_search.py)). searchNotes lists notes from P2's vector search with a 0.65 cutoff. The Ask tab, `/ask` and `/ask/stream` are gone since Project 4.1.
- **P1 Fields**: the language model extracts body part, severity, cause and date when a note is saved, and P1's filters narrow every search. P1's own search page and JSON notes file are no longer used by the app.
- **P3 RAG Evals** measured P2's retrieval on 80 golden questions and chose the search askNotes uses (99% hit rate vs 90% for vector). **Fuse**: BM25 (exact words) and vector search (meaning) run on the same question, and their scores are merged, 70% vector and 30% BM25, in plain code. **Rerank**: the MiniLM cross-encoder, a small model run locally by sentence-transformers (not Ollama), reads the question with each of the top 20 chunks and keeps the best 5. **Scores**: plain code compares the results with the golden set: hit rate@5, MRR and recall. **Judge**: qwen2.5:3b in Ollama grades generated answers for faithfulness and answer relevance. Scores and the judge run only in the evals, never on real questions. Every assistant question writes one row to P3's query log (`feature = 'agent'`, ids and numbers only); a failed log write drops the row, never the answer.
- **Journal** (Project 4.1): your Postgres notes with filters in plain SQL (body part contains the text, severity at least, a date range), newest first or ranked by meaning, plus a pain timeline per body part ([docs/journal](docs/journal/README.md)). It replaced Project 1's Search page.
- **Ollama** runs the models locally: `qwen2.5:3b` writes answers, picks tools, extracts fields and judges answers; `nomic-embed-text` turns notes and questions into vectors; **Postgres + pgvector** stores notes, chunks, vectors, the query log, saved facts and confirmed writes.

## The projects

| Project            | What it adds                                                                     | Status                                                                                            | Docs                                                   |
| ------------------ | -------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------- | ------------------------------------------------------ |
| 1. Semantic search | Extract fields from messy notes, search by meaning with filters                  | ✅ done ([tag](https://github.com/sabrahermassi/injury-journal-ai-agent/tree/p1-semantic-search)) | [docs/semantic-search](docs/semantic-search/README.md) |
| 2. Ask my notes    | Chunk long notes in Postgres + pgvector, answer questions with checked citations | ✅ done ([tag](https://github.com/sabrahermassi/injury-journal-ai-agent/tree/p2-ask-notes))       | [docs/ask-notes](docs/ask-notes/README.md)             |
| 3. RAG evals       | Keyword + vector search, fusion, reranking, measured with hit rate and MRR       | ✅ done ([tag](https://github.com/sabrahermassi/injury-journal-ai-agent/tree/p3-rag-evals))       | [docs/rag-evals](docs/rag-evals/README.md)             |
| 4. Assistant       | Tool loop with memory, confirmed writes, read-only text-to-SQL, answer checks, injection defenses, MCP server, hybrid router | ✅ done ([tag](https://github.com/sabrahermassi/injury-journal-ai-agent/tree/p4-assistant)) | [docs/assistant](docs/assistant/README.md)             |
| 4.1 Re-architecture | Measure RAG against CAG, SQL and summaries on one person's journal, move the agent to the winner, new UI (Assistant, New entry, Journal), then system design and SLOs | in progress: RAG with P3's search won and is connected; new UI built | [docs/redesign](docs/redesign/benchmark.md), [docs/journal](docs/journal/README.md) |
| 4.2 Production RAG | Add medical PDFs, then make the app production-ready and live | planned |  |
| 4.3 Real-world testing | Load test, simulated users, red team and chaos tests on the live app | planned |  |

Each project's README explains how it works, its files, and its own commands.

## Project 3 results

**Live demo:** https://ai-injury-journal-rag-evals.streamlit.app. It compares search configurations question by question, using test notes only ([how it's deployed](docs/rag-evals/deploy.md)).

![Results chart: hit rate, MRR, faithfulness and answer relevance for each search mode](docs/rag-evals/results.png)

| Mode                  | Hit rate@5 | MRR  | Faithfulness | Answer relevance |
| --------------------- | ---------- | ---- | ------------ | ---------------- |
| BM25                  | 0.78       | 0.64 | 0.94         | 0.85             |
| Vector                | 0.90       | 0.76 | 0.83         | 0.75             |
| Hybrid (RRF)          | 0.91       | 0.73 | 0.94         | 0.85             |
| Weighted 0.7 + MiniLM | 0.99       | 0.81 | 1.00         | 0.80             |

Hit rate@5 and MRR: 80 golden questions over 20 test notes, top 5. Faithfulness and answer relevance: the first 20 questions, judged by qwen2.5:3b.

**Chosen pipeline: weighted 0.7 + MiniLM** (weighted fusion of BM25 and vector, then a MiniLM cross-encoder reranks the top 20 down to 5). It finds the right note for 99% of questions against 91% for hybrid, and broke none. Better search did not clearly give better answers on the judged sample: the 3B answer model is now the limit. Every step's numbers: [results.md](docs/rag-evals/results.md). It was measured but not connected to the app until Project 4.1, which made it the search behind the agent's askNotes tool ([best_search.py](app/ask_notes/best_search.py)).

**Run it:**

```bash
uv run --env-file .env python -m app.rag_evals.compare --modes bm25 vector hybrid weighted-0.7+minilm --save final
uv run --env-file .env python -m app.rag_evals.judge --mode hybrid --judge-model qwen2.5:3b --limit 20   # once per mode
uv run python -m app.rag_evals.chart --results final                    # draws the chart, prints this table
uv run streamlit run app/rag_evals/ui.py                                # the demo, on http://localhost:8501
```

## Project 4 results

| Tool-choice eval (41 questions, 3 runs each) | Agent alone | With the hybrid router |
| -------------------------------------------- | ----------- | ---------------------- |
| Right tools                                  | 32/41       | 32/41                  |
| Average seconds                              | 2.50        | 1.76 (30% faster)      |
| Average LLM calls                            | 1.83        | 1.20 (34% fewer)       |

Right tools came out the same in every run. The saved files (`baseline.json`, `hybrid.json`) hold one run each: agent alone 2.62 s and 1.98 calls, hybrid 1.74 s and 1.20 calls. The table averages 3 back-to-back runs of each mode; those runs weren't saved.

Prompt injection: 6 of 7 counted cases pass; the one fail can change the answer's text, but can't save or run SQL. The misses that are left, the trade-offs and what's next: [docs/assistant](docs/assistant/README.md).

**Run it:**

```bash
uv run --env-file .env python -m app.assistant.chat                         # chat in the terminal
uv run --env-file .env python -m app.assistant.tool_choice --hybrid --compare eval/assistant/results/baseline.json
uv run --env-file .env python -m app.assistant.injection_eval               # prompt injection eval
uv run --env-file .env python -m app.assistant.mcp_server                   # MCP server, for Claude Desktop
```

In the web app, set `ASSISTANT_ROUTER=hybrid` in `.env` to turn the router on (default `agent`). [Connect Claude Desktop](docs/assistant/mcp-server.md).

## Folder structure

```
app/        Python AI service (FastAPI, port 8000): core/ shared, one folder per project
api/src/    TypeScript API (Express + Zod, port 3000): one folder per project
web/src/    React app (Vite, port 5173): one folder per project
tests/  eval/  data/  docs/   one folder per project, same names
```

Rule: shared code lives in `app/core/`. A later project may reuse an earlier project's code (Project 3 measures Project 2's retrieval); an earlier project never imports a later one. One exception since Project 4.1: `app/ask_notes/best_search.py` imports Project 3's retrievers, because Project 3's search won and askNotes uses it.

## Run the whole app

Requires Python 3.12+, [uv](https://docs.astral.sh/uv/), Node.js 22+, [Docker Desktop](https://www.docker.com/products/docker-desktop/) and [Ollama](https://ollama.com).

**Set up once**

```bash
git clone https://github.com/sabrahermassi/injury-journal-ai-agent.git
cd injury-journal-ai-agent
uv sync
(cd api && npm install)
(cd web && npm install)
ollama pull qwen2.5:3b
ollama pull nomic-embed-text
cp .env.example .env
docker compose up -d --wait
uv run --env-file .env python -m app.ask_notes.setup_db
```

**Start**, each in its own terminal:

| Terminal | Command                                         | Runs                 |
| -------- | ----------------------------------------------- | -------------------- |
| 1        | `docker compose up -d --wait`                   | Postgres, port 5432  |
| 2        | `uv run --env-file .env fastapi dev app/api.py` | Python AI, port 8000 |
| 3        | `cd api && npm run dev`                         | TS API, port 3000    |
| 4        | `cd web && npm run dev`                         | React, port 5173     |

Open http://localhost:5173.

## Commands

| Command                                        | What it does                              |
| ---------------------------------------------- | ----------------------------------------- |
| `docker compose up -d` / `docker compose down` | Start / stop Postgres (data is kept)      |
| `uv run --env-file .env pytest -q`             | All Python tests, database tests included |
| `uv run mypy app tests`                        | Python type checks                        |
| `cd api && npm test && npm run typecheck`      | TS API tests and type checks              |
| `cd web && npm run build && npm run lint`      | React build and lint                      |

Project-specific commands (benchmarks, indexing, experiments) are in each project's README.

## Tech stack

Python (FastAPI, Pydantic, uv, pytest, mypy, Streamlit, pandas, matplotlib) · TypeScript (Express, Zod, React, Vite, Vitest) · Postgres 17 + pgvector (psycopg 3) · Ollama (`qwen2.5:3b`, `nomic-embed-text`) · sentence-transformers + PyTorch (MiniLM reranker) · MCP Python SDK (`mcp`) · Docker Compose · GitHub Actions
