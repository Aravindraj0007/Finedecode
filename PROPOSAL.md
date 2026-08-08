# Architecture Proposal

- **Team name:** Team Glitch
- **Team code:** TEAM-071
- **Track:** AI for Strong Institutions
### Members

- **Aravindraj M** — [Aravindraj0007](https://github.com/Aravindraj0007)
- **Karthick N** — [Karthick-564](https://github.com/Karthick-564)
- **Kishore Muthupalani** — [Kishore-mp45](https://github.com/Kishore-mp45)
- **Santhiya Joe Harson J** — [joeharson](https://github.com/joeharson)

## 1. Problem
Customers often struggle to understand banking regulations, service charges, account rules, KYC policies, loan documents, and official circulars because information is spread across multiple websites and lengthy PDFs. First-time and less technically literate users may find this information especially difficult to locate, interpret, and compare.

## 2. Who it helps
Ravi is 62 and wants to apply for a small personal loan. He struggles to understand complex banking terms, eligibility rules, interest rates, and required documents. FinDecode explains the information in simple language using official bank sources.


## 3. Proposed solution
Build a multilingual Agentic AI platform using RAG that indexes official documents from India's top banks. The system extracts and structures document content, creates parent-child chunks, generates BAAI/bge-m3 embeddings, and stores them in Qdrant. At query time, a simple rule-based request classifier distinguishes between a user query alone and a user query accompanied by an uploaded document. The Retrieval Agent retrieves the relevant knowledge, and the Response Agent uses Llama-3.3-70b-versatile through an API to produce a grounded answer with source citations.

## 4. High-level architecture
![FinDecode High-Level Architecture](docs/High_level_architecture.jpeg)

## 5. Tech stack
| Layer | Technology |
|---|---|
| **Frontend** | React + Vite |
| **Backend** | FastAPI |
| **AI / RAG Framework** | LangChain |
| **Document Processing** | PyPDFLoader + PaddleOCR (PP-StructureV3) |
| **Chunking** | Parent-Child Chunking |
| **Embedding** | BAAI/bge-m3 |
| **Vector Database** | Qdrant |
| **LLM** | Llama-3.3-70B |
| **Routing** | Rule-Based Request Classifier |
| **Language** | Python + JavaScript (JSX) |
| **Version Control** | Git + GitHub |

## 6. Milestones to hackathon day
- [ ] Finalize the project setup and development plan
- [ ] Complete the core backend and AI functionality
- [ ] Complete the frontend and user interface
- [ ] Integrate all major components
- [ ] Test the complete system with real use cases
- [ ] Fix bugs and improve the overall system
- [ ] Prepare the final demo and presentation
- [ ] Complete documentation and final submission

## 7. Open questions / help needed
Feedback on our project approach and scope
Guidance on the expected final deliverables
