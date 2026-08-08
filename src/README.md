# FinDecode

> **Agentic AI-Powered Banking Knowledge Assistant**

FinDecode helps users understand banking information in simple language by answering questions from trusted, official banking documents. It uses Retrieval-Augmented Generation (RAG) to provide grounded answers with source citations.

## Problem

Banking information is often spread across lengthy documents and written in complex financial or legal language. This makes it difficult for users to understand:

- Account rules and charges
- KYC requirements
- Loan information
- Banking policies and regulations

## Solution

FinDecode combines document processing, retrieval, and generative AI to provide reliable banking assistance.

**Key capabilities:**

- Ask questions about official banking information
- Upload documents and ask questions about their contents
- Retrieve relevant information using semantic search
- Generate simple, grounded responses
- Provide source citations where available

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React + Vite |
| Backend | FastAPI |
| AI Framework | LangChain |
| Document Processing | PyPDFLoader, PaddleOCR |
| Chunking | Parent-Child Chunking |
| Embeddings | BAAI/bge-m3 |
| Vector Database | Qdrant |
| LLM | Llama-3.3-70b-versatile |

## High-Level Architecture

![FinDecode High-Level Architecture](docs/High_level_architecture.jpeg)

## How It Works

### 1. Knowledge Ingestion

Official banking documents are processed, structured, chunked, embedded, and indexed in Qdrant.

```text
Bank Documents
      ↓
Document Processing
      ↓
Parent-Child Chunking
      ↓
BGE-M3 Embeddings
      ↓
Qdrant
```

### 2. Query Processing

A user query is processed through the retrieval pipeline to find relevant information before generating the answer.

```text
User
 ↓
React Frontend
 ↓
FastAPI Backend
 ↓
Request Classification
 ↓
Retrieval
 ↓
Relevant Context
 ↓
Llama-3.3-70b-versatile
 ↓
Grounded Answer + Citations
```

### 3. Document Q&A

Users can upload supported documents and ask questions specifically about the uploaded content.

## Project Structure

```text
FinDecode/
├── frontend/          # React application
├── backend/           # FastAPI backend
│   ├── api/
│   ├── agents/
│   ├── ingestion/
│   ├── rag/
│   └── llm/
├── data/              # Document data
├── qdrant_db/         # Vector database
├── models/            # Model resources
├── scripts/            # Utility scripts
├── requirements.txt
└── README.md
```

## Getting Started

### Prerequisites

- Python 3.10+
- Node.js 18+
- npm
- Required LLM API key

### Backend

```bash
python -m venv venv
```

**Windows:**
```bash
venv\Scripts\activate
```

**macOS/Linux:**
```bash
source venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

### Frontend

```bash
cd frontend
npm install
cd ..
```

### Environment

Create a `.env` file and add the required API configuration:

```env
LLM_API_BASE_URL=your_api_base_url
LLM_API_KEY=your_api_key
LLM_MODEL_NAME=llama-3.3-70b-versatile
```

### Run the Application

Start the backend:

```bash
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

Start the frontend in another terminal:

```bash
cd frontend
npm run dev
```

## Example Queries

```text
What are the minimum balance requirements for a savings account?

What documents are required for KYC verification?

What are the eligibility requirements for a personal loan?
```

## Team

**FinDecode Team**

---

*Built for the hackathon to make banking information easier to understand.*
