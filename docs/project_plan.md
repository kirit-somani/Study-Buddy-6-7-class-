# NCERT Science AI Tutor (Curiosity Tutor) — Project Plan & Roadmap

## 1. Executive Summary & Architecture Evolution

This document outlines the architecture, completed milestones, and upcoming development roadmap for the **NCERT Science AI Tutor**.

> [!NOTE]
> **Why Streamlit Was Replaced**:
> Early iterations of this project utilized a monolithic Streamlit prototype (`app.py`) for quick exploratory validation. However, as requirements expanded to support **real-time token streaming (SSE)**, **rich interactive testing with instant visual grading**, **adaptive multi-view navigation** (Tutor Chat, Practice Mode, Chapter Test, Teacher Studio), and **production containerization**, the legacy Streamlit architecture was replaced with:
> 1. A robust **FastAPI backend** (`backend/api.py`) featuring lifespan startup loading, session memory, SSE streaming, and Groq LLM integration.
> 2. A high-performance **Vite + React 18 + TypeScript + Tailwind CSS frontend** (`frontend/`) providing seamless micro-animations, citations accordion, and responsive educational layouts.
> 3. Multi-stage **Docker containerization** (`Dockerfile` and `docker-compose.yml`) ensuring cross-platform reproducibility across macOS, Windows, and Linux.

---

## 2. Current Project File Tree

```
ncert_rag/
├── backend/                             # Python RAG pipeline & FastAPI service
│   ├── api.py                           # FastAPI service with lifespan loading & SSE streaming
│   ├── rag.py                           # Core RAG pipeline (PDF parser, Embedder, BM25, RRF)
│   ├── reranker.py                      # Cross-encoder reranker (6 lexical + semantic features)
│   ├── extractive.py                   # Extractive fallback answerer & coverage abstention
│   ├── grounding.py                    # Hallucination & claim verification layer
│   ├── grade_adapt.py                  # Readability scoring & grade vocabulary adaptation
│   ├── mcq_gen.py                      # Cloze-deletion MCQ & distractor generator
│   ├── query_proc.py                   # Intent classification, synonym expansion & follow-up resolution
│   ├── llm.py                          # Groq API client with exponential backoff & streaming
│   ├── lsa.py                          # Latent Semantic Analysis embedding model
│   ├── textproc.py                     # Text preprocessing, stemming, and sentence splitting
│   ├── chunker.py                      # Font-aware PDF section and semantic chunker
│   ├── main.py                         # CLI entry point (build / ask / chat)
│   ├── config.json                     # RAG pipeline parameters & threshold configuration
│   ├── query_classifier_nb.json        # Naive Bayes query intent classifier model
│   └── tests/                          # Automated pytest suite (72 tests)
│       ├── conftest.py
│       ├── test_rag_pipeline.py
│       ├── test_llm.py
│       └── test_api.py
├── frontend/                            # Modern Vite + React 18 + TypeScript + Tailwind UI
│   ├── src/
│   │   ├── components/
│   │   │   ├── ChatView.tsx             # Real-time SSE chat with status indicators & citations
│   │   │   ├── PracticeView.tsx         # Interactive practice (MCQs, short answer, case-based)
│   │   │   ├── TestView.tsx             # Chapter assessments with automated scoring & feedback
│   │   │   ├── TeacherView.tsx          # Teacher Studio worksheet & answer key generator
│   │   │   ├── Header.tsx               # Navigation, chapter selection, grade selector
│   │   │   └── CitationsAccordion.tsx   # Verified textbook citation badge & dropdown
│   │   ├── constants/
│   │   │   └── strings.ts               # Centralized UI copy & messages
│   │   ├── api.ts                       # Typed API client with SSE stream parser
│   │   ├── types.ts                     # TypeScript data contracts
│   │   ├── App.tsx                      # Main view routing & state management
│   │   ├── main.tsx                     # React root mount
│   │   └── index.css                    # Tailwind directives & design tokens
│   ├── package.json
│   ├── vite.config.js
│   ├── tsconfig.json
│   └── tailwind.config.js
├── data/                                # NCERT Class 6 & Class 7 textbook PDFs
│   ├── class6/                          # 12 textbook chapter PDFs
│   └── class7/                          # 12 textbook chapter PDFs
├── index_lsa/                           # Precomputed LSA vector index, TF-IDF model, and chunks
├── benchmark/
│   └── benchmark.jsonl                  # Gold standard question-answer benchmark dataset
├── results/
│   ├── retrieval_results.csv            # Retrieval evaluation metrics across models & modes
│   └── oos_calibration.csv              # Out-of-scope abstention precision-recall sweep
├── docs/                                # Project documentation & technical specifications
│   ├── ARCHITECTURE.md                  # Comprehensive system architecture & math formulation
│   ├── project_plan.md                  # Current roadmap, milestones & evolution log (this file)
│   ├── project_status.md                # System verification report & component status
│   ├── README_DOCKER.md                 # Docker guide for Windows, Mac & Linux
│   └── diagrams/                        # Architecture & sequence diagrams
├── Dockerfile                           # Multi-stage build (Node 20 build -> Python 3.12 runtime)
├── docker-compose.yml                   # Production/development container configuration
├── requirements.txt                     # Pinned Python backend dependencies
├── .env.example                         # Environment configuration template
└── README.md                            # Main project overview & startup instructions
```

---

## 3. Implemented Capabilities & Layer Breakdown

| Layer | Implemented Modules | Description | Status |
|-------|---------------------|-------------|:------:|
| **Document Ingestion** | `backend/rag.py`, `backend/chunker.py` | PyMuPDF text extraction, ligature and running line cleaning, semantic and section-based chunking across 24 chapters. | Completed |
| **Embeddings & Indexing** | `backend/lsa.py`, `backend/rag.py` | Dual vector indexing: from-scratch LSA (TF-IDF + randomized SVD) and dense neural baseline (`bge-small-en-v1.5`). | Completed |
| **Hybrid Retrieval** | `backend/rag.py` | Dense vector similarity + BM25 sparse keyword matching fused via Reciprocal Rank Fusion (RRF). | Completed |
| **Cross-Encoder Reranker**| `backend/reranker.py` | 6 interpretable lexical and semantic features (coverage, proximity, density, title match, cosine, position) without heavy transformer latency. | Completed |
| **Query Understanding** | `backend/query_proc.py` | Intent classification (direct, why/how, comparison, multi-concept), synonym expansion, and multi-turn follow-up resolution. | Completed |
| **Coverage & Abstention** | `backend/extractive.py` | IDF-weighted query coverage checking; automatically abstains when queries fall outside Grade 6–7 syllabus. | Completed |
| **LLM Generation** | `backend/llm.py` | Groq API integration (Llama 3.3 70B / GPT-OSS 120B) with automatic exponential backoff retry and token streaming. | Completed |
| **Fact Verification** | `backend/grounding.py` | Post-generation claim verification comparing LLM assertions against retrieved textbook passages. | Completed |
| **Grade Adaptation** | `backend/grade_adapt.py` | Flesch-Kincaid readability scoring and vocabulary simplification for 11–13 year old comprehension. | Completed |
| **Assessment Generator** | `backend/mcq_gen.py`, `backend/api.py` | Generates MCQs with chapter distractors, short answers, and case-based questions (with offline cloze fallback). | Completed |
| **FastAPI Backend** | `backend/api.py` | Asynchronous REST and Server-Sent Events (SSE) endpoints with lifespan model preloading. | Completed |
| **React 18 Frontend** | `frontend/src/` | SPA with Chat, Practice, Test, and Teacher modes, real-time streaming, and responsive design. | Completed |
| **Automated Testing** | `backend/tests/` | 72 automated pytest tests covering RAG pipeline, LLM client, and API contracts. | Completed (72/72 passing) |
| **Containerization** | `Dockerfile`, `docker-compose.yml` | Multi-stage container uniting React static build with FastAPI runtime. | Completed |

---

## 4. Phase-by-Phase Roadmap

### Phase 1 — Retrieval Core & Groundwork (Completed)
- [x] PyMuPDF ingestion for NCERT Science Grade 6 and Grade 7 (24 chapters, ~435 pages).
- [x] Ligature repair, running header/footer removal, sentence boundary normalization.
- [x] Dual embedding: from-scratch LSA (TF-IDF + SVD) and `BAAI/bge-small-en-v1.5`.
- [x] Sparse BM25 index and Reciprocal Rank Fusion (RRF).
- [x] Baseline evaluation on rule-generated question sets (`results/retrieval_results.csv`).

### Phase 2 — Reranking, Query Processing & Guardrails (Completed)
- [x] From-scratch cross-encoder reranker with 6 interpretability features.
- [x] Query classifier (rule-based + Naive Bayes fallback), query expansion, and follow-up resolver.
- [x] Coverage-based out-of-scope detector with precision-recall sweep (`calibrate_oos.py` -> `results/oos_calibration.csv`).
- [x] Flesch-Kincaid grade-level adaptation and vocabulary substitution rules.
- [x] Rule-based cloze MCQ generator (`mcq_gen.py`) for offline operations.

### Phase 3 — LLM Integration & Fast Inference (Completed)
- [x] Integrated official Groq SDK (`backend/llm.py`) for low-latency inference.
- [x] Structured system prompts enforcing strict textbook grounding with inline page citations (`[Class X | chYY | p.Z]`).
- [x] Server-Sent Events (SSE) streaming endpoint (`/api/ask/stream`) with status updates:
  1. *"Searching textbook..."*
  2. *"Writing answer..."*
  3. *"Verifying facts..."*
- [x] Post-generation hallucination checker (`grounding.py`) verifying claim coverage against retrieved chunks.
- [x] Adaptive follow-up actions: *"Explain simpler"* (with everyday analogies) and *"Give an example"*.

### Phase 4 — Frontend Overhaul: React 18 + TypeScript + Tailwind (Completed)
- [x] Replaced legacy Streamlit prototype with Vite + React 18 + TypeScript + Tailwind CSS application.
- [x] Created `ChatView`: Live SSE token streaming, verified badges, citation accordions, interactive follow-up buttons.
- [x] Created `PracticeView`: Chapter-specific quizzes, instant option feedback, and textbook explanations.
- [x] Created `TestView`: Timed chapter exams, automated grading engine, and diagnostic tutor recommendations.
- [x] Created `TeacherView`: One-click generation of printable worksheets and matching answer keys.
- [x] Zero inline styles, centralized UI copy in `frontend/src/constants/strings.ts`.

### Phase 5 — Full Test Suite & Multi-Stage Dockerization (Completed)
- [x] Built comprehensive 72-test suite (`backend/tests/`) spanning RAG pipeline, LLM client, and API routes.
- [x] Created multi-stage `Dockerfile`:
  - **Stage 1 (Node.js 20)**: Builds optimized production bundle of React frontend.
  - **Stage 2 (Python 3.12)**: Installs dependencies and runs FastAPI, serving both API endpoints and the static SPA frontend.
- [x] Configured `docker-compose.yml` with persistent cache volumes for HuggingFace embeddings.

### Phase 6 — Benchmark Curation & Curriculum Evaluation (Current / Active)
- [ ] **Human Review of Benchmark**: Systematically review all 204+ items in `benchmark/benchmark.jsonl` using the review CLI (`python benchmark/benchmark.py review`).
- [ ] **Curriculum Expansion**: Add ≥60 hand-written conceptual application and experimental design questions.
- [ ] **Ablation Studies**: Re-run comparative evaluations comparing:
  - Dense (LSA) vs Dense (BGE-small) vs BM25 vs Hybrid (RRF)
  - With vs without cross-encoder reranker
  - Section-aware chunker vs fixed page chunker

### Phase 7 — Advanced Capabilities & Enhancements (Future)
- [ ] **Multi-Modal Retrieval**: Extract diagrams, tables, and experimental figures from NCERT PDFs and display them alongside answers.
- [ ] **Speech / Audio Integration**: Text-to-speech for younger readers and voice question input.
- [ ] **Progress Tracking**: Client-side storage of student test performance over time.

---

## 5. How to Run the System

### Option A: Docker (Recommended)
```bash
# 1. Copy environment variables and configure your Groq key
cp .env.example .env

# 2. Build and launch the container
docker compose up --build

# 3. Access the web interface at http://localhost:8000
```

### Option B: Local Development
```bash
# Terminal 1 — Backend (FastAPI)
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn backend.api:app --reload --port 8000

# Terminal 2 — Frontend (Vite + React)
cd frontend
npm install
npm run dev

# Terminal 3 — Run Pytests
pytest backend/tests -v
```
