# FinDecode agent (`AGENT_MODE`)

`backend/agent/` wraps the existing pipeline (`search.run_retrieval`, then
`answer.run_response`) in a small LangGraph `StateGraph`. It adds three cheap decisions around
the expensive steps: analysing the question first, retrying retrieval once
when the evidence looks weak, and checking the answer claim by claim.

It is **off by default** (`AGENT_MODE=false`). The fixed pipeline stays in place
so both can be run through `eval/run_eval.py` and compared. The agent is kept
only if it wins on the numbers below.

## Graph

```mermaid
flowchart TD
    START([start]) --> A[analyse_query<br/>LLM]
    A -- out of scope --> R1[/polite refusal/] --> END([end])
    A -- ambiguous --> R2[/clarifying question/] --> END
    A -- proceed --> RET[retrieve<br/>run_retrieval]
    RET --> G{grade_evidence<br/>no LLM}
    G -- sufficient --> GEN[generate<br/>run_response, LLM]
    G -- "weak, no retry yet" --> RW[rewrite_query<br/>LLM]
    G -- "weak, retry used" --> GEN
    RW -- new query --> RET
    RW -- "no new query" --> GEN
    GEN --> V[verify_answer<br/>number check, then LLM;<br/>skipped for refusals]
    V --> END
```

Every node is a plain function: it reads the state and returns only the keys
it changes. `trace` and `llm_calls` use an `operator.add` reducer, so each node
appends its own entry.

`run_agent(query, *, collection_name, document_name, query_type)` returns the same
dict as `run_response` plus:

| Key | Meaning |
|---|---|
| `needs_clarification`, `clarifying_question` | the agent asked a question back instead of answering |
| `agent_trace` | `[{node, decision, duration_ms}, ...]` in execution order (also in the API response) |
| `llm_calls` | LLM calls made by the agent (the `generate` call is counted when it had evidence to send) |

## Nodes

| Node | What it does | LLM? |
|---|---|---|
| `analyse_query` | Returns `{in_scope, needs_clarification, clarifying_question, search_query}`. Refuses clearly off-topic questions (sports, trivia). Asks a question back only when a key subject is missing, e.g. "what are the charges?". Never asks for uploaded-document questions, because the document supplies the subject. Otherwise it rewrites the question as a self-contained search query and expands abbreviations (MAB -> monthly average balance). The **original** question is still what gets answered. | 1 call |
| `retrieve` | `search.run_retrieval(search_query, ...)`: bank detection, bank+RBI filter, vector search, rerank to top 5. | no (embedding + rerank) |
| `grade_evidence` | Evidence is weak if there are no sources, or the top rerank score is below `AGENT_WEAK_EVIDENCE_SCORE` (default 0.2). If there are no rerank scores (reranker off), it is weak when no content word of the query appears in the retrieved text. | no |
| `rewrite_query` | Writes one alternative query in different terms, such as the formal wording in bank policies ("non-maintenance charges"). It runs **at most once**. | 1 call |
| `generate` | `answer.run_response(original_query, context, query_type)`: JSON answer with `answer_found`, citations checked word-for-word against the retrieved text, and the existing refusal paths. | 1 call |
| `verify_answer` | First a deterministic number check (every number in the answer must appear in the cited clauses). If that passes and `AGENT_LLM_VERIFY=true` (default), an LLM checks the answer against the cited clauses and the retrieved evidence and returns `{supported, unsupported_claims}`. | 0 or 1 call |

### Verification rule

`run_response` already guarantees that each **cited clause** appears in the
retrieved text. It does not guarantee that the **answer sentence** says what
those clauses say: a wrong number or an added condition can sit next to a
valid citation. Verification covers that gap in two steps.

**1. Number check (deterministic, no LLM).** Every number in the answer
(amounts, rates, limits, periods) must appear in the text of the clauses it
cites. Numbers are compared after normalisation: commas and trailing decimal
zeros are dropped and currency signs, `%` and units are ignored, so "₹1,000"
matches "Rs. 1000", "7.6%" matches "7.60 %" and "30 days" matches "30". A
number not found counts as an unsupported main claim: the answer is refused
(below) without an LLM call, and the trace records the missing numbers. This
catches the costliest error, a wrong figure about money, for free.

**2. LLM verifier** (only if step 1 passed; set `AGENT_LLM_VERIFY=false` to
skip it and measure in the eval whether it adds value):

- **Main point unsupported** (`supported: false`): the answer is replaced with
  "I couldn't verify an answer to this against the documents...", with no
  citations and `no_results: true`. A refusal is better than a confident wrong
  figure about money.
- **Main point supported, minor details not**: the answer and citations are
  kept, and `warning` lists the unverified details so the user can check them.
- **Skipped** for refusals, LLM-down fallbacks (which already carry a warning)
  and uncited answers. There is nothing to verify.

The verifier decides what counts as the main point. That judgement is a
known weakness (see open questions).

Regenerating the answer with the verifier's feedback was considered and not
built. It would add a fourth or fifth LLM call, and a second answer still has
to be verified again.

### Rewritten queries keep bank names

Retrieval filters on the banks named in the search text. If a rewrite drops
"SBI", the search silently widens to every bank; if it adds "HDFC", it narrows
to a bank the user never asked about. `_safe_search_query` therefore requires
the set of banks detected in the rewrite to equal the set in the original
question, and keeps the original otherwise.

### Privacy of the trace

`agent_trace` is returned to the client and each step is logged at INFO, so a
step's `decision` is a short category ("proceed: rewritten query", "retry with
rewritten query") and never contains the question or its rewrite. The
rewritten query is logged only at DEBUG; INFO logs carry its length and a short
SHA-1 hash (`query_fingerprint`).

## Latency and cost: does each call earn its place?

On this CPU-only deployment, **retrieval dominates**: bge-m3 query embedding
plus cross-encoder reranking of 20 candidates. On Groq, each extra
`gpt-oss-120b` call adds about **1-3 s**, including the hidden reasoning tokens.

| Path | LLM calls | Extra cost vs. fixed pipeline |
|---|---|---|
| out of scope / clarification | 1 | *saves* a retrieval and a generation |
| normal | 3 (analyse, generate, verify) | +2 calls (~2-6 s) |
| weak evidence | 4 (+ rewrite) and 2 retrievals | +3 calls and one more full retrieval (the expensive part on CPU) |
| refusal from `generate` | 2-3 | verification skipped |

Why each call might earn its place:

- **analyse_query** is the only call that can make a request *cheaper*: it
  ends off-topic or ambiguous questions before retrieval runs. It also gives
  retrieval a cleaner query. bge-m3 matches "monthly average balance" in the
  documents better than "MAB".
- **rewrite_query** runs only when the evidence looks weak. That is exactly
  the case where the fixed pipeline either refuses or answers from poor
  evidence.
- **verify_answer** pays for faithfulness: it catches answers whose citations
  are valid but whose text is not supported by them. If the eval shows
  `run_response`'s word-for-word citation check already catches nearly all of
  these, this call should be removed first.

## Failure behaviour

The agent never blocks an answer because one of its own steps failed:

| Failure | Behaviour |
|---|---|
| `analyse_query` LLM error or bad JSON | proceed with the original query (trace: `fallback: original query`) |
| rewrite is empty or drops a bank name | keep the original query |
| `rewrite_query` LLM error or no new query | skip the retry and generate from the current evidence |
| still weak after the retry | generate anyway. `run_response` can answer "not found", and `MIN_RERANK_SCORE`, if set, refuses inside it. The agent never refuses on score alone. |
| `generate` LLM down | unchanged `run_response` behaviour: unverified clauses plus a warning; verification is skipped |
| `verify_answer` LLM error or bad JSON | keep the answer (its citations are already checked word-for-word) |
| retrieval raises | propagates to the API's 503 handler, as in the fixed pipeline |

`run_retrieval` and `run_response` are called through their modules
(`search.run_retrieval`, `answer.run_response`), exactly as `backend/api/chat.py`
does. The eval harness patches those module
attributes to capture sources and timings, so it still sees every call. On a
retry it records the **last** retrieval, which is also the evidence the answer
is generated from.

## What decides whether the agent stays

Run `eval/run_eval.py` twice on the same index, with `AGENT_MODE=false` and
`AGENT_MODE=true`, and compare:

| Metric | The agent should... |
|---|---|
| answer_correct (answerable questions) | not drop. Rewrites and retries should raise it. |
| refusal rate on answerable questions | not rise. The verifier and clarification could make it too cautious. |
| correct refusals (unanswerable, advice, injection) | stay at or above the baseline |
| faithfulness | rise. This is what `verify_answer` is for. |
| doc_hit@5 / page_hit@5 | rise on questions with abbreviations or informal wording |
| p50 / p95 total latency, LLM calls per question | be reported next to the quality gain |

Also count, per node, how often each decision fires (out of scope,
clarification, retry, verifier refusal) from `agent_trace`. A step that almost
never fires, or never changes the outcome, costs latency without adding value
and should be removed.

## Open questions

- `AGENT_WEAK_EVIDENCE_SCORE=0.2` is a starting guess. Calibrate it on the
  rerank scores of correct and incorrect eval answers.
- The verifier is an LLM grading an LLM, so it can wrongly reject a correct
  answer. Track how often it refuses answers the judge marks correct.
- The gold set has no deliberately ambiguous questions. Add a few before
  trusting the clarification path.
- A clarification is returned with `no_results: false` and
  `needs_clarification: true`. The eval harness records `needs_clarification`
  and scores a clarification as "clarified" (counted as declining for
  out-of-scope questions), not as an answer.
