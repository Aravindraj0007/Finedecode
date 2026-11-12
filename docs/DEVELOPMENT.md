# Developing FinDecode

How to set up, test, lint, run and package FinDecode. Every `make` target is a
thin wrapper; the raw command is shown next to it so nothing depends on `make`.

## Tooling, and why

| Tool | Used for | Why this one |
|---|---|---|
| [uv](https://docs.astral.sh/uv/) | Python env + dependencies | One tool for the venv, Python 3.10 and a cross-platform lockfile (`uv.lock`); much faster than pip. |
| `pyproject.toml` | the dependency list | Single source of truth. `uv.lock` pins every transitive version; `requirements.txt` is *generated* from it for pip users. |
| ruff | Python lint | One fast tool replacing flake8 + isort + pyupgrade; configured in `pyproject.toml`. |
| pytest | Python tests | Runs the `unittest` tests; 214 tests, no network, no models. |
| oxlint + vite | web UI lint/build | Already the frontend's tools (`frontend/package.json`). |
| Docker / compose | packaging | Reproducible CPU image; models and index stay outside it. |
| GitHub Actions | CI | Runs lint + tests + frontend build on every push/PR (`.github/workflows/ci.yml`). |

## Setup

Prerequisites: [uv](https://docs.astral.sh/uv/getting-started/installation/) and Node 20.19+ or 22.12+ (for the UI; Vite 8 needs one of these, CI uses Node 22).

```bash
cp .env.example .env          # then fill in LLM_API_KEY and SARVAM_API_KEY
make install                  # = uv sync  &&  (cd frontend && npm ci)
```

`uv sync` creates `.venv/` with Python 3.10 and installs the locked versions,
including the dev group (pytest, ruff, httpx, fpdf2). Use `uv sync --no-dev` for
a runtime-only environment. Prefix commands with `uv run` (it re-syncs `.venv`
from `uv.lock` first) or activate `.venv`.

pip users: `pip install -r requirements.txt` (runtime deps only, CPU torch).
Never edit `requirements.txt` by hand; after changing `pyproject.toml` run
`uv lock` and `make requirements`.

**Windows:** `make` is not available in PowerShell/cmd. Run it from Git Bash or
WSL, or use the raw commands below (set env vars with `$env:NAME="value"` in
PowerShell instead of the `NAME=value cmd` prefix).

## Everyday commands

| make | raw command |
|---|---|
| `make test` | `HF_HUB_OFFLINE=1 uv run pytest -q` |
| `make lint` | `uv run ruff check .` and `cd frontend && npm run lint` |
| `make format-check` | `uv run ruff format --check .` (not enforced yet, see below) |
| `make run-api` | `uv run uvicorn backend.main:app --reload --port 8000` |
| `make run-web` | `cd frontend && npm run dev` (http://localhost:5173) |
| `make corpus` | `uv run python scripts/build_raw_pdfs.py` |
| `make verify-gold` | `uv run python eval/verify_gold.py` |
| `make ingest` | `uv run python scripts/ingest_all.py` (indexes `data/raw` into `QDRANT_PATH`; add `--recreate` to delete the bank collection first, e.g. after changing the embedder or chunking) |
| `make eval RUN=name` | see [Evaluation](#evaluation) |
| `make docker-build` | `docker compose build` |

Tests never load the embedding/reranker models or call the LLM/Sarvam APIs: they
use fakes and `unittest.mock`. `HF_HUB_OFFLINE=1` turns any accidental model
download into a failure instead of a multi-GB download.

### Lint policy

`ruff check` runs rules E, F, I, B and UP and passes on the current code. The
few ignored rules (long lines, deliberate late imports, `zip()` without
`strict=`, FastAPI's `File()` defaults, one false positive in
`backend/language/sarvam.py`) are listed in `pyproject.toml` with a reason each.

`ruff format --check` would reformat 54 files today, so it is not part of CI;
enabling it is a single "format everything" commit to do when no branches are
in flight.

## CPU vs CUDA

The lockfile installs **CPU-only torch 2.6.0** on every platform, from the
PyTorch CPU index (`[tool.uv.sources]` in `pyproject.toml`). This keeps installs
and the Docker image small (the default Linux torch wheel pulls ~2.5 GB of CUDA
libraries) and matches how the project is evaluated (CPU only).

To use an NVIDIA GPU locally:

1. In `pyproject.toml`, change the `pytorch-cpu` index URL to the CUDA build
   matching your driver, e.g. `https://download.pytorch.org/whl/cu124`.
2. `uv lock && uv sync` (don't commit these two changes).
3. In `.env`: `EMBEDDING_DEVICE=cuda` and `RERANKER_DEVICE=cuda`.

`.env.example` and the `config.py` defaults use `cpu` for both devices.

## Where things live

| Path | What | In git? |
|---|---|---|
| `models/embeddings/` | BGE-M3 embedder and BGE reranker weights (`EMBEDDING_CACHE_DIR`, `RERANKER_CACHE_DIR`), downloaded from Hugging Face on first use | no |
| `qdrant_db/` | embedded Qdrant index (`QDRANT_PATH`); locked by one process at a time | no |
| `data/corpus/documents.jsonl` | the bank/RBI document text the index is built from | yes |
| `data/raw/` | PDFs rendered from the corpus by `make corpus` (`RAW_DATA_DIR`) | no |
| `.eval/` | per-run eval indexes and raw run records | no |
| `eval/results/` | eval summaries (created by the first run) | yes |
| `backend/uploads/session_documents/` | user uploads (`UPLOAD_DIR`) | no |

## Environment variables

Read by `config.py` (pydantic-settings) from the environment, then `.env`.
Defaults are in `config.py`; the template is `.env.example`.

| Group | Variables |
|---|---|
| LLM (OpenAI-compatible, Groq by default) | `LLM_API_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL_NAME`, `LLM_TEMPERATURE`, `LLM_MAX_TOKENS`, `LLM_TIMEOUT_SECONDS`, `LLM_JSON_MODE`, optional `MIN_RERANK_SCORE`; evaluation only: `LLM_PROVIDER` (`groq` or `file_bridge`), `LLM_BRIDGE_DIR`, `LLM_BRIDGE_TIMEOUT_SECONDS` |
| Agent ([AGENT.md](AGENT.md)) | `AGENT_MODE`, `AGENT_WEAK_EVIDENCE_SCORE`, `AGENT_LLM_VERIFY` |
| Sarvam (translation / speech) | `SARVAM_API_KEY` (empty or the `.env.example` placeholder = not configured), `SARVAM_TIMEOUT_SECONDS` |
| Models | `EMBEDDING_MODEL_NAME`, `EMBEDDING_DEVICE`, `EMBEDDING_CACHE_DIR`, `EMBEDDING_BATCH_SIZE`, `RERANKER_MODEL_NAME`, `RERANKER_DEVICE`, `RERANKER_CACHE_DIR`, `RERANKER_BATCH_SIZE` |
| Chunking | `PARENT_CHUNK_SIZE`, `PARENT_CHUNK_OVERLAP`, `CHILD_CHUNK_SIZE`, `CHILD_CHUNK_OVERLAP` |
| Qdrant / retrieval | `QDRANT_PATH`, `QDRANT_BANK_COLLECTION`, `QDRANT_UPLOADED_COLLECTION`, `QDRANT_BATCH_SIZE`, `RETRIEVAL_INITIAL_TOP_K`, `RETRIEVAL_TOP_N`, `QDRANT_TIMEOUT_SECONDS`, `PIPELINE_TIMEOUT_SECONDS` |
| Data / uploads | `RAW_DATA_DIR`, `UPLOAD_DIR`, `MAX_UPLOAD_SIZE_MB`, `UPLOAD_RETENTION_HOURS` (uploads older than this are deleted at startup; default 24) |
| App | `APP_HOST`, `APP_PORT`, `APP_DEBUG`, `LOG_LEVEL`, `CORS_ORIGINS` |
| Hugging Face | `HF_HUB_OFFLINE=1` (tests, or offline use once models are cached); `HF_HOME` (set in Docker to the models volume) |
| Frontend (build time) | `VITE_API_BASE_URL` (default `http://localhost:8000`) |

## Docker

```bash
cp .env.example .env            # fill in keys
make corpus && make ingest      # once, on the host: builds ./qdrant_db (or copy an index in)
docker compose up --build       # UI http://localhost:8080, API http://localhost:8000
```

- One `Dockerfile`, two targets: `backend` (python:3.10-slim, `uv sync --frozen
  --no-dev`, CPU torch, non-root user `app` uid 1000, healthcheck on
  `/api/health`) and `frontend` (Vite build served by nginx).
- **Models are not baked into the image.** `./models` and `./qdrant_db` are
  mounted; models download into `./models` on first request and are reused.
  `HF_HOME` points into the same volume. On Linux the host folders must be
  writable by uid 1000.
- Compose forces `EMBEDDING_DEVICE=cpu`/`RERANKER_DEVICE=cpu` and the container
  paths, overriding `.env`.
- The API runs a single uvicorn worker: embedded Qdrant locks `qdrant_db`, so
  don't run the container and a local `make run-api` on the same index at once.
- `VITE_API_BASE_URL` is baked into the UI at build time and must be reachable
  from the browser (a host URL, not `http://backend:8000`).

## Evaluation

The full workflow, metrics and gold set are in [EVAL.md](EVAL.md). In short:

```bash
make corpus                       # data/corpus -> data/raw PDFs
make verify-gold                  # gold evidence is on the stated pages
make eval RUN=my-change           # builds .eval/qdrant_my-change once, then runs + scores
```

Raw equivalent of `make eval RUN=x`:

```bash
QDRANT_PATH=.eval/qdrant_x uv run python scripts/ingest_all.py      # skip if the index exists
QDRANT_PATH=.eval/qdrant_x uv run python eval/run_eval.py --run x --citation-page-base 1 --resume
```

Override the page base with `CITATION_PAGE_BASE=0` for runs of the baseline
code. The eval needs `LLM_API_KEY` and `SARVAM_API_KEY` and takes hours on CPU,
which is why CI does not run it.

## CI

`.github/workflows/ci.yml` runs on every push and pull request:

- **backend:** uv (cached on `uv.lock`) installs Python 3.10 and the locked
  dependencies with CPU torch (`uv sync --locked` also fails if the lockfile is
  stale), then `ruff check .` and `pytest` with `HF_HUB_OFFLINE=1`.
- **frontend:** Node 22, `npm ci`, `npm run lint`, `npm test`, `npm run build`.
