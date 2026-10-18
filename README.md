# NCERT Science AI Tutor (Curiosity Tutor)

A curriculum-grounded AI Science Tutor for CBSE/NCERT Grade 6 and Grade 7 students. It features hybrid retrieval (dense embeddings + BM25 with Reciprocal Rank Fusion), from-scratch cross-encoder reranking, Groq LLM answer generation, hallucination verification, and interactive practice and test modes.

---

## 🌟 Key Features

1. **Curriculum Grounding & Fact Verification**: Answers are synthesized strictly from NCERT science textbook passages, complete with inline citations (`[Class X | chYY | p.Z]`) and a *"Verified from NCERT Textbook"* badge.
2. **Out-of-Scope Protection**: Automatically abstains on questions outside the Grade 6–7 syllabus with a helpful limitation message rather than guessing or hallucinating.
3. **Real-Time Streaming**: Token-by-token streaming via Server-Sent Events (SSE) with live progress states (*"Searching textbook..."* $\to$ *"Writing answer..."* $\to$ *"Verifying facts..."*).
4. **Adaptive Explanations**:
   - **"Explain simpler"**: Breaks down complex topics using everyday analogies (cooking, playing) for 10–12 year olds.
   - **"Give an example"**: Provides relatable, real-world illustrations.
5. **Interactive Practice & Chapter Quiz**:
   - **Practice Mode**: Instant feedback on MCQs, conceptual questions, and case-based problems with textbook explanations.
   - **Test Mode**: Chapter assessments with automated scoring, percentage summary, and diagnostic tutor feedback.
   - **Teacher Studio**: Generate printable homework worksheets and answer keys with one-click copying.

---

## 📁 Project Architecture

```
ncert_rag/
├── backend/                 # Python RAG pipeline & FastAPI service
│   ├── api.py               # FastAPI backend with lifespan loading & SSE streaming
│   ├── rag.py               # Core RAG pipeline (PDF loader, Embedder, BM25, RRF)
│   ├── reranker.py          # Cross-encoder reranker (6 lexical + semantic features)
│   ├── extractive.py       # Extractive answerer & coverage-based abstention
│   ├── grounding.py        # Hallucination & claim verification layer
│   ├── grade_adapt.py      # Readability scoring & grade vocabulary adaptation
│   ├── mcq_gen.py          # Cloze-deletion MCQ & distractor generator
│   ├── query_proc.py       # Query classification, expansion & follow-up resolution
│   ├── llm.py              # Groq API client with exponential backoff & streaming
│   ├── lsa.py              # Latent Semantic Analysis embedding model
│   ├── textproc.py         # Text preprocessing, stemming, and sentence splitting
│   ├── chunker.py          # PDF section and semantic chunker
│   ├── main.py             # CLI interface for build/ask/chat
│   ├── config.json         # RAG pipeline parameters & threshold configuration
│   ├── query_classifier_nb.json # Naive Bayes query intent classifier model
│   └── tests/              # 72 automated pytest test suites
│       ├── test_rag_pipeline.py
│       ├── test_llm.py
│       ├── test_api.py
│       └── conftest.py
├── frontend/                # Vite + React + TypeScript + Tailwind CSS UI
│   ├── src/
│   │   ├── components/      # ChatView, PracticeView, TestView, TeacherView, Header, etc.
│   │   ├── constants/       # strings.ts (100% centralized copy, no hardcoded strings)
│   │   ├── api.ts           # Streaming API client with anonymous session handling
│   │   ├── types.ts         # TypeScript data contracts
│   │   ├── App.tsx          # Main layout & view routing (zero inline styles)
│   │   ├── main.tsx         # React root
│   │   └── index.css        # Tailwind directives and custom design tokens
│   ├── package.json
│   ├── vite.config.js
│   └── tsconfig.json
├── data/                    # Class 6 & Class 7 NCERT textbook PDFs
├── index_lsa/               # Prebuilt LSA vector index, TF-IDF model, and chunks
├── docs/                    # Architecture, project plans, and docker documentation
│   ├── architecture.md
│   ├── project_plan.md
│   ├── project_status.md
│   ├── README_DOCKER.md
│   └── diagrams/
├── Dockerfile               # Multi-stage container build (Node.js build -> Python 3.12 runtime)
├── docker-compose.yml       # Production/development docker-compose with hf_cache volume
├── .dockerignore            # Excludes node_modules, venvs, and cache files
├── requirements.txt         # Pinned Python dependencies
├── .env.example             # Template for environment variables
└── README.md
```

---

## 🐳 Docker Setup & Startup Guide (macOS & Windows)

Docker is the recommended cross-platform way to run the entire project. Both frontend and backend run in a single container with zero manual Python or Node.js environment configuration required.

### 1. One-Time Docker Installation

- **Mac Users (Apple Silicon M1/M2/M3/M4 or Intel)**:
  1. Download and install **[Docker Desktop for Mac](https://www.docker.com/products/docker-desktop/)**.
  2. Launch Docker Desktop and wait until the whale icon in the menu bar indicates the Docker engine is running.
- **Windows Users (Windows 10 / 11)**:
  1. Download and install **[Docker Desktop for Windows](https://www.docker.com/products/docker-desktop/)**.
  2. During installation, ensure **"Use WSL 2 instead of Hyper-V"** is checked.
  3. Start Docker Desktop and confirm the status says **"Engine running"** in the bottom-left corner.

---

### 2. Configure Environment & API Key

1. **Clone the repository and enter the directory**:
   ```bash
   git clone <repo-url>
   cd ncert_rag
   ```

2. **Create your `.env` file**:
   - **macOS / Linux / Git Bash**:
     ```bash
     cp .env.example .env
     ```
   - **Windows PowerShell**:
     ```powershell
     Copy-Item .env.example .env
     ```
   - **Windows Command Prompt (cmd)**:
     ```cmd
     copy .env.example .env
     ```

3. **Add your Groq API key**:
   Open `.env` in any text editor (Notepad, VS Code, etc.) and add your key:
   ```env
   GROQ_API_KEY=gsk_your_actual_groq_api_key_here
   GROQ_MODEL=openai/gpt-oss-120b
   PORT=8000
   HOST=0.0.0.0
   INDEX_DIR=index_lsa
   ```

---

### 3. Build & Download Startup Dependencies

Run the following command in your terminal / PowerShell:

```bash
docker compose up --build
```

#### What happens automatically on first startup:
1. **Frontend Compilation**: Node.js 20 container installs npm dependencies and compiles the React TypeScript frontend into optimized static files (`frontend/dist`).
2. **Backend Environment Setup**: Python 3.12-slim container installs PyTorch (CPU-optimized) and required NLP libraries.
3. **Model Weight Downloads**: Hugging Face and Sentence-Transformer embedding models are downloaded and cached in a named volume (`hf_cache`). Once downloaded, they persist across restarts and will not re-download.
4. **FastAPI Unified Launch**: The server starts on port `8000`, hosting both the web app and all API endpoints.

---

### 4. Access the Application

Once the terminal outputs `Uvicorn running on http://0.0.0.0:8000`:
- **Interactive Web App**: Open **[http://localhost:8000](http://localhost:8000)** in your browser.
- **Interactive API Swagger Docs**: Open **[http://localhost:8000/docs](http://localhost:8000/docs)**.

---

### 5. Common Docker Commands

#### Run in Background (Detached Mode)
To run the server in the background and free up your terminal:
```bash
docker compose up -d
```

#### View Live Server Logs
```bash
docker compose logs -f
```

#### Stop the Server
```bash
docker compose down
```

#### Run Automated Tests in Docker
Run all 72 pytest test suites inside the exact container environment:
```bash
docker compose run --rm ncert pytest backend/tests -v
```

#### Download / Refresh NCERT Textbook PDFs (Inside Docker)
If you ever need to re-download the NCERT Class 6 & 7 PDFs:
```bash
docker compose run --rm ncert python backend/download_data.py
```

#### Rebuild the Vector Index (Inside Docker)
```bash
# Build from-scratch LSA index (default, no external GPU required)
docker compose run --rm ncert python backend/main.py build --embedder lsa --index index_lsa

# Build Sentence-Transformer pretrained dense index
docker compose run --rm ncert python backend/main.py build --embedder st --index index_st
```

---

### 6. Cross-Platform Troubleshooting

- **Port Conflict (`bind: address already in use: 8000`)**:
  If another process is using port 8000, change the port mapping in `docker-compose.yml` to `"8080:8000"` and open `http://localhost:8080`.
- **Windows File Line Endings (`CRLF`)**:
  All container scripts execute through standard Python modules without dependency on shell line endings.
- **Model Cache Persistence**:
  The named volume `hf_cache` stores models in `/root/.cache/huggingface`. To reset or clear cached models, run `docker volume rm ncert_rag_hf_cache`.

---

## 🚀 Local Development Setup (Without Docker)

### 1. Prerequisites

- Python 3.10+
- Node.js 18+ and npm
- A Groq API key (free tier available at [console.groq.com](https://console.groq.com/keys))

---

### 2. Environment Setup

1. **Clone and enter repository**:
   ```bash
   cd ncert_rag
   ```

2. **Create and activate a Python virtual environment**:
   ```bash
   python3 -m venv venv
   source venv/bin/activate      # On Windows: .\venv\Scripts\activate
   ```

3. **Install Python dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Install Frontend dependencies**:
   ```bash
   cd frontend
   npm install
   cd ..
   ```

5. **Configure Environment Variables**:
   ```bash
   cp .env.example .env
   ```
   Add your Groq API key:
   ```env
   GROQ_API_KEY=gsk_your_actual_groq_key_here
   GROQ_MODEL=openai/gpt-oss-120b
   PORT=8000
   HOST=0.0.0.0
   INDEX_DIR=index_lsa
   ```

---

## 💻 Running Locally

Run both servers concurrently in separate terminal windows:

### Terminal 1: FastAPI Backend
```bash
source venv/bin/activate         # Windows: .\venv\Scripts\activate
uvicorn backend.api:app --reload --port 8000
```
- API Health Check: `http://localhost:8000/api/health`
- Interactive API Docs (Swagger): `http://localhost:8000/docs`

### Terminal 2: React Frontend (Vite)
```bash
cd frontend
npm run dev
```
Open your browser at **`http://localhost:5173`**.

---

## 📦 Single-Service Deployment (Production Mode Without Docker)

FastAPI is configured to serve the compiled React frontend directly, enabling single-port deployment on port 8000.

1. **Build the React bundle**:
   ```bash
   cd frontend
   npm run build
   cd ..
   ```

2. **Start the unified FastAPI server**:
   ```bash
   uvicorn backend.api:app --host 0.0.0.0 --port 8000
   ```

3. **Access the application**:
   Open **`http://localhost:8000`** in any web browser.

---

## 🧪 Running Automated Tests

Run the full Python test suite (72 passing tests covering pipeline components, Groq client, and FastAPI endpoints):

```bash
# Run all tests
pytest backend/tests -v

# Run specific test suites
pytest backend/tests/test_rag_pipeline.py -v
pytest backend/tests/test_llm.py -v
pytest backend/tests/test_api.py -v
```

---

## 🔒 Security & Privacy

- **API Keys**: Stored exclusively via environment variables (`.env`). `.env` is ignored by `.gitignore` and never committed.
- **Student Privacy**: No personal data (PII) is logged or persisted. Sessions use anonymous ephemeral UUIDs stored in browser memory/sessionStorage.
