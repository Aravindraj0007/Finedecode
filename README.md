# <!-- Team name --> · Tech for Good 2026

Team repository for **Build with AI: Code for Communities** — GDG Coimbatore
(hackathon **Aug 8–9, 2026**, GRD College).

Everything your team does lives here from day one: the proposal, code, docs, and
progress. Organizers follow along through this repo, so keep it active.

## Start here
1. **Fill in [`PROPOSAL.md`](./PROPOSAL.md)** and commit it by **Jul 24, 11:59 PM IST**. That's your Ideation-Phase submission.
2. **Add your teammates** as collaborators (Settings → Collaborators), or ask your organizer to add them by GitHub username.
3. **Build in the open** — commit early and often. Put source in `/src`, notes and diagrams in `/docs`.

## Repo layout
| Path | For |
|------|-----|
| `PROPOSAL.md` | Your architecture proposal (the submission) |
| `/src` | Application code |
| `/docs` | Design notes, diagrams, research |
| Issues | Track tasks; use the **Progress update** template for weekly check-ins |

## Ground rules
- Teams are **2–4 people**.
- Keep the repo **public** — it's part of the open-source, tech-for-good spirit and helps judging.
- Use the four SDG tracks; build something that helps a real community.

Questions? Ping the organizers in the mixer WhatsApp group or open an issue.

— GDG Coimbatore · TiE Kovai Con · GRD College · Startup Culture
=======
# FinDecode: Agentic AI-Powered Banking Knowledge Assistant

## About the Project

**FinDecode** is an Agentic AI-powered Banking Knowledge Assistant that answers customer queries using official banking documents through a **Retrieval-Augmented Generation (RAG)** pipeline. It also supports document-specific question answering by allowing users to upload **PDFs, DOCX, images, and text files**.

The system is designed for **multilingual, source-grounded, and cost-effective** banking assistance. It indexes official documents from India's top banks, retrieves relevant knowledge using parent-child chunking and BAAI/bge-m3 embeddings in Qdrant, and generates grounded answers with citations using **Llama-3.3-70b-versatile**.

---

## Problem Statement

Customers often struggle to understand banking regulations, service charges, account rules, KYC policies, loan documents, and official circulars because:

- Information is **spread across multiple websites** and lengthy PDFs.
- Official documents use **complex legal/financial language**.
- First-time and less technically literate users find this information especially difficult to **locate, interpret, and compare**.
- There is **no single, intelligent system** that can answer banking queries from trusted sources.

---

## Proposed Solution

Build a **multilingual Agentic AI platform** using RAG that:

1. **Extracts and structures** document content using PyPDFLoader and PP-StructureV3.
2. **Creates parent-child chunks** and generates BAAI/bge-m3 embeddings.
3. **Stores** embeddings in Qdrant for fast, accurate retrieval.
4. **Classifies** requests using a rule-based classifier (query-only vs. query + uploaded document).
5. **Retrieves** relevant knowledge with parent-child retrieval for context-rich results.
6. **Generates** grounded, accurate answers with source citations using Llama-3.3-70b-versatile through an API.

---

## Tech Stack

| Component                  | Technology                          |
| -------------------------- | ----------------------------------- |
| **Frontend**               | React (Vite)                        |
| **Backend**                | FastAPI                             |
| **Framework**              | LangChain                           |
| **Workflow / Routing**     | Rule-Based Request Classification   |
| **PDF Loader**             | PyPDFLoader                         |
| **OCR / Document Structure** | PaddleOCR — PP-StructureV3        |
| **Chunking**               | Parent-Child Chunking               |
| **Embedding**              | BAAI/bge-m3                         |
| **Vector Database**        | Qdrant Embedded                     |
| **LLM**                    | Llama-3.3-70b-versatile             |

---

## High-Level Architecture

```text
                              USER
                                │
                                ▼
                         Frontend (React Vite)
                                │
                                ▼
                         FastAPI Backend
                                │
                                ▼
                  Rule-Based Request Classifier
                                │
                  ┌─────────────┴─────────────┐
                  │                           │
                  ▼                           ▼
        User bank query             User Query + Upload
           (general)                        │
                  │                    File Type Detection
                  │                         │
                  └─────────────┬───────────┘
                                ▼
                         Retrieval System
                                │
                  ┌─────────────┼─────────────┐
                  │             │             │
                  ▼             ▼             ▼
           Metadata Filter   BGE-M3       Context Builder
                                │
                                ▼
                          Qdrant (VectorDB)
                                │
                                ▼
                  Parent-Child Retrieval (Chunking)
                                │
                                ▼
                         Relevant Context
                                │
                                ▼
                      Response Generation
                                │
                                ▼
                   Llama-3.3-70b-versatile
                           (API Key)
                                │
                                ▼
                    Grounded Answer + Citations
```

---

## Three-Workflow Architecture

FinDecode uses three distinct workflows that collaborate to process queries:

### 1. Rule-Based Request Classifier
- **Determines** whether the request contains only a user query or a user query together with an uploaded file.
- **Routes** query-only requests to the permanent banking knowledge retrieval path.
- **Routes** upload-based requests to the document-specific processing and retrieval path.
- **Uses deterministic rules** rather than an additional LLM or Supervisor Agent — fast, reliable, and cost-effective.

### 2. Retrieval Workflow
- Receives the retrieval request after the rule-based classifier determines the required path.
- **Applies** relevant metadata filters (bank name, document type, etc.).
- **Creates** the query embedding using BAAI/bge-m3.
- **Searches** Qdrant for relevant child chunks.
- **Retrieves** the associated parent context to preserve broader document meaning.
- **Builds** the evidence context for the Response Agent.

### 3. Response Workflow
- Receives the user question and retrieved evidence.
- **Uses** Llama-3.3-70b-versatile through the configured API.
- **Generates** a grounded and understandable response based on retrieved evidence.
- **Provides** source/page citations when available and avoids unsupported claims.

---

## Knowledge Ingestion Pipeline

The knowledge ingestion pipeline prepares official bank documents for retrieval. **PyPDFLoader** is the primary loader for text-based PDFs. **PP-StructureV3** is used when a PDF is scanned, image-based, or requires advanced document-structure extraction such as tables and layout.

```text
Official Bank Documents
         │
         ▼
    File Type Detection
         │
    ┌────┼────────────────┐
    │    │                │
    ▼    ▼                ▼
  PDF  Complex/Scanned  Other Text
    │    │                │
    ▼    ▼                ▼
  PyPDF PP-StructureV3  Native Parser
  Loader (OCR+Structure)
    │    │                │
    └────┴────────────────┘
         │
         ▼
    Parent-Child Chunking
         │
         ▼
    BAAI/bge-m3 Embeddings
         │
         ▼
    Qdrant Embedded
    (bank_knowledge)
```

---

## Runtime Query Workflow

At runtime, the request is first classified using simple rule-based logic. The Retrieval Agent searches Qdrant and retrieves child chunks together with their parent context. The Response Agent generates the final grounded response.

```text
User Query
     │
     ▼
React Frontend
     │
     ▼
FastAPI Backend
     │
     ▼
Rule-Based Request Classification
     │
     ├──── Query Only ──────────────┐
     │                              │
     └──── Query + PDF/Image/DOC ───┤
                                    ▼
                             Retrieval System
                                    │
                          Metadata / Query Filtering
                                    │
                             BGE-M3 Embedding
                                    │
                              Qdrant Search
                                    │
                           Child Chunk Matches
                                    │
                          Retrieve Parent Context
                                    │
                             Context Builder
                                    │
                          Response Generation
                                    │
                                    ▼
                      Llama-3.3-70b-versatile
                               (API Key)
                                    │
                                    ▼
                        Grounded Answer + Citations
```

---

## Project Structure

```text
FinDecode/
│
├── frontend/                              # React + Vite frontend application
│   ├── src/
│   │   ├── components/                    #   Reusable UI components
│   │   ├── pages/                         #   Page-level components
│   │   ├── services/                      #   API service modules
│   │   └── App.jsx                        #   Root React component
│   ├── public/                            #   Static public assets
│   ├── package.json                       #   Node.js dependencies
│   └── vite.config.js                     #   Vite build configuration
│
├── backend/                               # FastAPI server & business logic
│   ├── main.py                            #   Application entry point
│   ├── api/                               #   API route handlers
│   │   ├── chat.py                        #     Chat query endpoints
│   │   ├── upload.py                      #     File upload endpoints
│   │   └── health.py                      #     Health check endpoint
│   │
│   ├── agents/                            #   Agent modules
│   │   ├── retrieval_agent.py             #     Retrieval Agent (parent-child search)
│   │   └── response_agent.py              #     Response Agent (answer + citations)
│   │
│   ├── routing/                           #   Request routing
│   │   └── request_classifier.py          #     Rule-based request classifier
│   │
│   ├── ingestion/                         #   Document ingestion pipeline
│   │   ├── pdf_loader.py                  #     PDF text extraction (PyPDFLoader)
│   │   ├── structure_parser.py            #     PP-StructureV3 (OCR + structure)
│   │   ├── metadata.py                    #     Metadata generation
│   │   ├── chunker.py                     #     Parent-child chunking
│   │   ├── embedder.py                    #     BAAI/bge-m3 embedding generation
│   │   └── ingest_pipeline.py             #     Full pipeline orchestrator
│   │
│   ├── rag/                               #   Retrieval-Augmented Generation
│   │   ├── retriever.py                   #     Core vector similarity search
│   │   ├── parent_child_retriever.py      #     Parent-child retrieval strategy
│   │   ├── metadata_filter.py             #     Metadata-based filtering
│   │   ├── context_builder.py             #     Context assembly from chunks
│   │   ├── prompt_builder.py              #     LLM prompt construction
│   │   └── qdrant_manager.py              #     Qdrant client & collection mgmt
│   │
│   ├── llm/                               #   Large Language Model integration
│   │   ├── llama_api_client.py            #     Llama-3.3-70b API client
│   │   └── prompts.py                     #     System prompt templates
│   │
│   ├── uploads/                           #   Uploaded file storage
│   │   └── session_documents/             #     Session-specific uploads
│   │
│   └── utils/                             #   Shared utilities
│       ├── logger.py                      #     Centralized logging config
│       ├── config.py                      #     Config access helpers
│       └── helpers.py                     #     General-purpose helpers
│
├── data/                                  # Document data storage
│   ├── raw/                               #   Original bank PDFs
│   ├── processed/                         #   Cleaned text files
│   ├── chunks/                            #   Serialized chunk data
│   └── metadata/                          #   Extracted metadata JSON
│
├── qdrant_db/                             # Qdrant vector database storage
│   ├── bank_knowledge/                    #   Pre-indexed bank document vectors
│   └── uploaded_documents/                #   User-uploaded document vectors
│
├── models/                                # Model weight cache
│   └── embeddings/                        #   BAAI/bge-m3 model cache
│
├── scripts/                               # Utility scripts
│   ├── ingest_all.py                      #   Ingest all documents in data/raw/
│   ├── rebuild_embeddings.py              #   Rebuild all embeddings & collections
│   └── update_bank.py                     #   Add/update docs for a specific bank
│
├── config.py                              # Central configuration (Pydantic Settings)
├── requirements.txt                       # Python dependencies
├── .env                                   # Environment variables (not committed)
├── .env.example                           # Example environment variables template
├── .gitignore                             # Git ignore rules
└── README.md                              # This file
```

---

## Getting Started

### Prerequisites

- **Python 3.10+** installed on your system.
- **Node.js 18+** and **npm** for the React frontend.
- **Llama-3.3-70b-versatile** API key from [Groq](https://console.groq.com/) or another provider.
- **Git** for version control.

### Installation

1. **Clone the repository**

   ```bash
   git clone https://github.com/your-username/FinDecode.git
   cd FinDecode
   ```

2. **Set up the backend**

   ```bash
   # Create and activate a virtual environment
   python -m venv venv

   # Windows
   venv\Scripts\activate

   # macOS / Linux
   source venv/bin/activate

   # Install Python dependencies
   pip install -r requirements.txt
   ```

3. **Set up the frontend**

   ```bash
   cd frontend
   npm install
   cd ..
   ```

4. **Configure environment variables**

   Copy the `.env.example` file to `.env` and configure your specific settings:

   ```bash
   cp .env.example .env
   ```

   Ensure you update the LLM API configuration inside `.env`:
   ```bash
   # Set your Llama API key and endpoint
   LLM_API_BASE_URL=https://api.groq.com/openai/v1
   LLM_API_KEY=your_groq_api_key_here
   LLM_MODEL_NAME=llama-3.3-70b-versatile
   ```

5. **Ingest bank documents** *(optional — required for banking queries)*

   Place official bank PDF documents in `data/raw/` and run:

   ```bash
   python scripts/ingest_all.py
   ```

6. **Start the application**

   ```bash
   # Terminal 1 — Start the FastAPI backend
   uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload

   # Terminal 2 — Start the React frontend
   cd frontend
   npm run dev
   ```

   - Backend API: **http://localhost:8000** (docs at `/docs`)
   - Frontend UI: **http://localhost:5173**

---

## Usage

### General Banking Queries

Ask questions about banking regulations, service charges, account rules, KYC policies, or loan documents. The system searches its indexed knowledge base using parent-child retrieval and provides grounded answers with citations.

### Document Upload & Q&A

Upload your own **PDF, DOCX, image, or text** files and ask questions specifically about the uploaded content. The document is processed using the appropriate parser (PyPDFLoader or PP-StructureV3) and made available for retrieval.

### Example Queries

- "What are the minimum balance requirements for SBI savings accounts?"
- "Explain the KYC verification process for HDFC Bank."
- "What are the penalty charges for premature FD withdrawal in ICICI Bank?"

---


## Scripts

| Script                           | Description                                              |
| -------------------------------- | -------------------------------------------------------- |
| `scripts/ingest_all.py`          | Runs the full ingestion pipeline on all docs in `data/raw/` |
| `scripts/rebuild_embeddings.py`  | Re-generates embeddings and rebuilds Qdrant collections     |
| `scripts/update_bank.py`         | Adds or updates documents for a specific bank               |

---

## License

This project is licensed under the **MIT License**.
