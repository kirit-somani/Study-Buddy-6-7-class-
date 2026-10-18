# ==============================================================================
# Multi-Stage Cross-Platform Dockerfile (macOS Apple Silicon/Intel & Windows)
# Stage 1: Build Frontend (Node.js)
# Stage 2: Serve Backend & Built Frontend (Python 3.12)
# ==============================================================================

# --- Stage 1: Frontend Build ---
FROM node:20-slim AS frontend-builder
WORKDIR /app/frontend

COPY frontend/package*.json ./
RUN npm install

COPY frontend/ ./
RUN npm run build

# --- Stage 2: Backend & Runtime ---
FROM python:3.12-slim AS runner

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HF_HOME=/cache/huggingface \
    PORT=8000 \
    HOST=0.0.0.0

# Install wamerican for /usr/share/dict/words (used by text repair in rag.py)
RUN apt-get update \
    && apt-get install -y --no-install-recommends wamerican curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install CPU-only PyTorch first to prevent downloading heavy CUDA binaries
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

# Install Python requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend code, data, indexes, and configuration
COPY backend/ ./backend/
COPY data/ ./data/
COPY index_lsa/ ./index_lsa/
COPY index_st/ ./index_st/

# Copy compiled frontend from Stage 1 for unified single-service serving
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:8000/api/health || exit 1

# Start FastAPI serving both API and React frontend
CMD ["python", "-m", "uvicorn", "backend.api:app", "--host", "0.0.0.0", "--port", "8000"]
