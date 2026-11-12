# FinDecode: project status

*Last updated: 12 November 2026. Branch: `final`.*

FinDecode answers questions about Indian bank charges, rules and RBI regulations
from official documents, and shows the page each answer comes from. Users can ask
in English, Hindi or Tamil (by text or voice), or upload their own bank PDF and ask
about it.

This file summarises what has been done, what was measured, what is still open,
and what comes next. Details live in the linked docs.

---

## 1. Where things are

| Item | Location |
|---|---|
| Best, complete code | branch **`final`** (worktree `../wt/final`) |
| Original hackathon code | branch `main` (not yet updated) |
| Evaluation method and results | [`docs/EVAL.md`](EVAL.md), `eval/results/*.json` |
| The agent's design | [`docs/AGENT.md`](AGENT.md) |
| Setup, tests, Docker, CI | [`docs/DEVELOPMENT.md`](DEVELOPMENT.md) |
| Frontend structure and API contract | [`docs/FRONTEND.md`](FRONTEND.md) |
| Session handoff for Claude Code | `CLAUDE.md` in the main checkout |

**Health of `final`:** 215 backend tests and 20 frontend tests pass; `ruff` and the
frontend linter are clean; the frontend build passes.

---

## 2. What was done

### Phase 0: audit of the hackathon code
These problems were found and confirmed by running the code:
- **Wrong pages:** every indexed chunk had `page = 0`, so every page citation was wrong.
- **Dead model:** the configured LLM (`llama-3.3-70b-versatile`) no longer existed on Groq.
- **Fake health check:** `/api/health` always said "ok".
- **No real refusals:** off-topic questions ("Who won FIFA?") got 5 random "relevant clauses".
- **No bank filtering:** a question about SBI returned Indian Bank, Union and HDFC pages.
- **Prompt-injection risk:** retrieved document text, including user uploads, went into the system prompt.
- **Bad metadata:** RBI was tagged as a bank; credit-card documents were labelled "Recurring Deposit"; a regex turned "Annexure A1" into "Annexure ₹1".
- **False README claims:** OCR (a stub), DOCX/image upload (PDF only), "agentic" (two plain function calls), a working classifier (always returned the same answer).

### Phase 1: measure before fixing
- **Corpus:** the original PDFs were never committed, so all 67 documents were rebuilt from the text stored in the old index. They are in `data/corpus/documents.jsonl` and rendered to 881 PDF pages in `data/raw/`.
- **Gold set:** `eval/questions.jsonl` has 51 questions:
  - 33 English answerable;
  - 6 Hindi/Tamil;
  - 6 unanswerable;
  - 1 advice;
  - 1 injection;
  - 4 ambiguous.

  Each answerable question names its document, page and evidence, and `eval/verify_gold.py` checks them.
- **Harness:** `eval/run_eval.py` measures retrieval hit rate, page accuracy, bank precision, judged correctness and faithfulness, citation precision, refusals, latency and cost.

### Phase 2: fixes
- **Retrieval and citations:**
  - correct page numbers, including page spans, with each citation pointing at the page where the clause actually is;
  - the question's bank is detected and used as a filter, with RBI always included;
  - the context no longer repeats the same text.
- **Generation and safety:**
  - the system prompt holds instructions only, and documents go in an untrusted `<documents>` block;
  - real refusals ("not found" / "couldn't verify"), with no more dumping of unrelated clauses;
  - a clear message when the LLM's usage limit is reached.
- **API and operations:**
  - upload hardening: the PDF type is checked before saving, files are deleted on failure, and uploads are kept for 24 hours;
  - a delete endpoint for uploaded PDFs;
  - a real health check;
  - JSON logs with request IDs;
  - per-request token and latency tracking;
  - logs record a fingerprint of each question, not the question text;
  - model loading is thread-safe.
- **Languages:** Sarvam translation retries once on timeout; if translation or speech fails, the user still gets the answer in English.

### Phase 3: new capabilities
- **LangGraph agent** (`backend/agent/`, enabled with `AGENT_MODE`): analyse the question → search → grade the evidence → retry once with a rewritten query → answer → verify. Verification first checks that every number appears in the evidence, then optionally asks an LLM.
- **Upload guardrails:**
  - Aadhaar, PAN, phone, email and account numbers are hidden before indexing;
  - instruction-like text inside uploaded PDFs is removed.
- **Freshness:** each document's effective date is extracted and shown.
- **Code-mixed language:** Tamil or Hindi with English bank terms is handled instead of asking "which language?".
- **Engineering:** `uv` with CPU-only torch; the unused OCR library was removed; Docker, Makefile, GitHub Actions CI and `ruff`.

### Reviews and clean-up
Four independent reviews were run: correctness, AI-engineer necessity, end-user usefulness and frontend engineering. Every accepted item was applied.
- **Removed:**
  - dead code and stub scripts;
  - the synthetic bank-comparison demo, which showed fake numbers under real bank names;
  - hackathon proposal files;
  - the committed 76 MB index file.
- **Renamed honestly:** `retrieval/`, `generation/`, `agent/`, `language/`.
- **Frontend redesign for first-time users:**
  - a welcome screen with example questions and a statement of limits;
  - citation cards showing title, bank, page and date;
  - staged waiting messages with Cancel, and Retry;
  - voice "We heard: …" and fast "Listen";
  - a "Remove PDF" button;
  - Hindi/Tamil labels;
  - self-hosted fonts, and accessibility fixes.

---

## 3. Architecture

**Plain pipeline (`AGENT_MODE=false`):** question → Sarvam translation if needed →
bge-m3 search in Qdrant, filtered to the bank plus RBI → rerank the top 20 to 5 →
one LLM call writes a JSON answer → citations are checked word for word → translate
back if needed.

**Agent (`AGENT_MODE=true`):**

```mermaid
flowchart TD
    Q([Question]) --> A["analyse_query<br/>LLM: in scope? ambiguous? search query"]
    A -->|out of scope| R1([Polite refusal])
    A -->|too vague| R2([Clarifying question])
    A -->|proceed| B["retrieve<br/>search + bank filter + rerank"]
    B --> C{"grade_evidence<br/>no LLM"}
    C -->|weak, first time| D["rewrite_query<br/>LLM, at most once"]
    D -->|new query| B
    D -->|no change| E
    C -->|strong| E["generate<br/>LLM: answer + verified citations"]
    E --> F{"verify_answer<br/>1. number check, no LLM<br/>2. LLM check, optional"}
    F -->|supported| OK([Answer + sources])
    F -->|details unsure| W([Answer + warning])
    F -->|not supported| X([Couldn't verify, won't guess])
```

---

## 4. Results so far

### Retrieval (no LLM involved, fully valid; 33 English questions)
| | Original code | After fixes |
|---|---|---|
| Correct page in top 5 | 45% | **91%** |
| Retrieved pages from the asked-about bank | 60% | **91%** |
| Correct document in top 5 | 100% | 97% |

The original 45% is understated: pages were all 0, so it could only match page-1 answers.

### Original code, end to end (generator gpt-oss-120b on Groq; approximate)
53% of answers correct; 42% of the time it dumped raw clauses instead of answering;
5 of 8 refusal tests passed; about 3,200 prompt tokens per question.

### Agent vs. no agent (12-question subset; Claude Sonnet answers and judges)
| | B: no agent | C: agent |
|---|---|---|
| Factual questions (4) | 2 correct, 1 partial, 1 wrong | 2 correct, 1 partial, 1 wrong |
| Should-decline questions (4) | 4/4 | 4/4 |
| Vague questions ("What are the charges?") | "not found" | asks a clarifying question |
| LLM calls per question | 1.0 | 2.2 |

- The evaluation found a bug in the agent's number check: it refused a correct answer. The bug was fixed and the answer re-measured as correct.
- 12 questions is a small sample.

**Not usable:** the overnight Groq runs (`phase2`, `phase3`, `phase3_agent`). The free
limit (200k tokens per day) ran out partway, so most answers in those runs are
rate-limit fallbacks. Only their retrieval numbers count.

---

## 5. Known limitations
- **Wrong figure next to a real citation:** both versions said Rs 1,000 for a small locker (the document says Rs 500, and Rs 1,000 is the large-locker fee on the same page). Neither citation checks nor the number check can catch this.
- **Page numbers** refer to the rebuilt PDFs, not the banks' original files.
- **Speed:** on this CPU-only machine, search plus reranking takes about 20 seconds per question.
- **Groq free tier:** about 200k tokens per day. The agent uses roughly twice the LLM calls of the plain pipeline.
- **No conversation memory:** each question stands alone.
- **No OCR:** scanned PDFs can't be read; text PDFs only.
- **Romanised Hindi/Tamil** ("kitna hai") is treated as English.
- **Hindi/Tamil interface labels** were machine-written; a native speaker should check them.

---

## 6. Decisions

**Made:**
- Measure before fixing; keep a feature only if the numbers support it.
- Answer generation in production uses Groq (`openai/gpt-oss-120b`). The evaluation uses Claude Sonnet through a file bridge, because the Groq free limit can't cover it.
- B vs. C is compared on a 12-question subset to save tokens.

**Rejected or deferred as not needed now:**
- chat history;
- answer ratings;
- an in-app PDF viewer;
- invented "official URLs";
- hybrid search, until dense recall is measured;
- follow-up memory (deferred).

**Pending, waiting on the owner:**
- Should the agent be **on or off by default**? The recommendation is on, because it handles vague questions better, at about twice the LLM calls.

---

## 7. Next steps
1. **Decide the agent default** and set `AGENT_MODE` accordingly.
2. **Rewrite `README.md`:** it still has the hackathon template, a leftover merge marker and false claims. Make it short and honest, with the architecture diagram and the results above.
3. **Merge `final` into `main`.** Set `LLM_MAX_TOKENS=1500` in your local `.env` (it is still 500).
4. **Clean up:** remove the extra git worktrees under `../wt/` and `.claude/worktrees/`, with the owner's approval.
5. **Optional, each needing numbers:**
   - Speed up reranking (fewer candidates or a smaller English reranker), checking that page accuracy holds.
   - Try the owner's idea: a cheap rule-based check for vague questions before the agent's first LLM call.
   - Grade the remaining 37 questions of the original-code run with the same Sonnet judge, for a full A-vs-B answer comparison.

---

## 8. Tools installed on this machine (not part of the project)
| Tool | Status | Note |
|---|---|---|
| `graphifyy` (pip) | installed | knowledge-graph tool for coding assistants; not used by FinDecode |
| `headroom-ai` (pip) | installed, **not used** | prompt-compression library; its command-line launcher fails on this Windows setup |
| `claude-mem` plugin | installed, **disabled** | can send session content to external services (cmem.ai, OpenRouter, PostHog) |
| `ecc` plugin | enabled (was already) | about 30 hooks, including a "state the facts" check before the first shell command each session; no outbound network calls found in its hooks |
