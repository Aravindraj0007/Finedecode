# FinDecode

**Bank rules explained, with the page to prove it.**

FinDecode answers questions about Indian bank charges, account rules, loans, cards
and RBI regulations. It answers only from official documents, and every answer
cites the document and page it came from. Users can ask in English, Hindi or Tamil,
by text or voice, or upload their own bank PDF (for example a loan agreement) and
ask about it.

It is a retrieval-augmented generation (RAG) system with an optional **agentic
workflow** built in LangGraph: it can refuse out-of-scope questions, ask clarifying
questions, retry a weak search once, and check an answer against its evidence
before showing it.

> Not financial advice. Answers cover only the documents FinDecode has, and
> charges change often. Always confirm with your bank.

---

## How it works

```mermaid
flowchart LR
    U([Question<br/>EN / हिन्दी / தமிழ்]) --> T[Sarvam<br/>translate to English]
    T --> R["Retrieve<br/>bge-m3 search in Qdrant<br/>filtered to the bank + RBI<br/>rerank top 20 → 5"]
    R --> G["Generate<br/>LLM writes a JSON answer<br/>with quoted clauses"]
    G --> V["Verify citations<br/>every quote must match<br/>the retrieved text"]
    V --> B[Translate back]
    B --> A([Answer + sources<br/>title · bank · page · date])
```

With `AGENT_MODE=true`, the middle steps run as a LangGraph agent:

```mermaid
flowchart TD
    Q([Question]) --> A["analyse_query<br/>LLM: in scope? ambiguous? search query"]
    A -->|out of scope| R1([Polite refusal])
    A -->|too vague| R2([Clarifying question])
    A -->|proceed| B["retrieve"]
    B --> C{"grade_evidence<br/>no LLM"}
    C -->|weak, first time| D["rewrite_query<br/>LLM, at most once"]
    D -->|new query| B
    D -->|no change| E
    C -->|strong| E["generate"]
    E --> F{"verify_answer<br/>1. numbers must appear in the evidence<br/>2. optional LLM check"}
    F -->|supported| OK([Answer + sources])
    F -->|details unsure| W([Answer + warning])
    F -->|not supported| X([Couldn't verify, won't guess])
```

Details: [docs/AGENT.md](docs/AGENT.md).

**Key design choices**
- **Translate, then retrieve.** Questions are translated to English before searching, because the documents are in English.
- **Small chunks to search, large chunks to answer from.** Searching uses ~500-character chunks; the LLM sees the surrounding ~2,000-character section.
- **Bank-aware filtering.** "SBI minimum balance" searches SBI and RBI documents only, not every bank.
- **Citations are checked, not trusted.** A quoted clause must appear word for word in the retrieved text, and it is shown with the page it is on.
- **Documents are untrusted data.** Retrieved text, including user uploads, goes in a fenced block that the model is told never to obey. Uploads are also screened for hidden instructions, and Aadhaar, PAN, phone, email and account numbers are hidden before indexing.

---

## Results

Measured on a 51-question gold set. Each answerable question names the exact
document and page that contain the answer. Method and full numbers:
[docs/EVAL.md](docs/EVAL.md).

**Retrieval (33 English questions):**

| | Original hackathon code | Now |
|---|---|---|
| Correct page in top 5 | 45% | **91%** |
| Retrieved pages from the asked-about bank | 60% | **91%** |

**Agent vs. no agent (12-question subset, same code and LLM):**

| | No agent | Agent |
|---|---|---|
| Factual questions | 2 correct, 1 partial, 1 wrong | 2 correct, 1 partial, 1 wrong |
| Should-decline questions (off-topic, advice, injection) | 4/4 declined | 4/4 declined |
| Vague questions ("What are the charges?") | "not found" | asks a clarifying question |
| LLM calls per question | 1.0 | 2.2 |

12 questions is a small sample. The agent is **off by default** (`AGENT_MODE=false`).

---

## Tech stack

| Part | Choice |
|---|---|
| API | FastAPI (Python 3.10) |
| Frontend | React 19 + Vite, plain CSS |
| Embeddings / reranker | BAAI/bge-m3 / BAAI/bge-reranker-v2-m3 (sentence-transformers, CPU) |
| Vector store | Qdrant (embedded, local folder) |
| LLM | `openai/gpt-oss-120b` via Groq (any OpenAI-compatible API) |
| Agent | LangGraph |
| Hindi/Tamil, voice | Sarvam AI (translation, speech-to-text, text-to-speech) |
| Tooling | uv, ruff, pytest, Docker, GitHub Actions |

---

## Quick start

You need Python 3.10, [uv](https://docs.astral.sh/uv/), Node 22, a Groq API key and
(for Hindi/Tamil and voice) a Sarvam API key.

```bash
cp .env.example .env              # fill in LLM_API_KEY and SARVAM_API_KEY
make install                      # uv sync + npm ci in frontend/
make corpus                       # render the document corpus to PDFs in data/raw/
make ingest                       # build the search index (about 2.5 h on CPU the first time)
make run-api                      # API on http://localhost:8000  (docs at /docs)
make run-web                      # app on http://localhost:5173
```

On Windows without `make`, run the raw commands listed in
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md). Docker is optional (`make docker-build`).

Tests: `make test` (215 backend tests) and `cd frontend && npm test` (20 frontend tests).

---

## Project layout

```text
backend/
  api/         chat, upload, health endpoints
  retrieval/   search, bank filter, reranker, Qdrant store, context building
  generation/  prompts, answer + citation checks, LLM client, token usage
  agent/       LangGraph workflow
  language/    Sarvam translation and speech
  guardrails/  PII redaction, injection screening (uploads)
  ingestion/   PDF loading, chunking, metadata, document dates, embeddings
frontend/      React app
eval/          gold questions, evaluation harness, results
scripts/       corpus building and ingestion
docs/          AGENT, EVAL, DEVELOPMENT, FRONTEND, PROJECT_STATUS
```

---

## Limitations

- **Coverage is partial.** 67 documents from 10 institutions: SBI, HDFC, ICICI, Axis, Kotak, Union Bank, Indian Bank, Canara Bank, Bank of Baroda and RBI.
- **Page numbers** refer to PDFs rebuilt from the original document text; the original bank PDFs were not available.
- **A wrong figure can sit next to a real citation.** If a page lists several fees, the model can pick the wrong one, and neither check catches it (seen once in evaluation).
- **No OCR.** Scanned PDFs and photos can't be read.
- **No conversation memory.** Each question stands alone.
- **Speed.** On a CPU-only machine, search plus reranking takes about 20 seconds per question.
- **Groq free tier.** About 200k tokens per day; the agent uses roughly twice the LLM calls.
- **Romanised Hindi/Tamil** ("kitna hai") is treated as English.

Full status, decisions and next steps: [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md).

## License

MIT, see [LICENSE](LICENSE).
