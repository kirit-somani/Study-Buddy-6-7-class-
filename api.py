"""
FastAPI backend for the NCERT Science RAG tutor.

No LLM, no external API calls beyond model loading.

Endpoints:
  GET  /health                        → {"status": "ok", "chunks": N}
  POST /ask                           → answer a question
  POST /mcq                           → generate MCQs for a chapter
  POST /short_answer                  → generate fill-in-the-blank questions
  GET  /readability?text=...          → readability scores for a passage
  POST /session/reset                 → clear conversation history for a session
  GET  /chapters                      → list available chapters

Run:
    uvicorn api:app --reload --port 8000

Dependencies: fastapi, uvicorn (added to requirements.txt).
No LLM, no Anthropic, no Ollama.
"""
import json
import os
import uuid
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from grade_adapt import format_adapted_answer, readability
from grounding import GroundingChecker
from mcq_gen import MCQGenerator
from query_proc import QueryProcessor
from rag import RAG
from reranker import Reranker

# ---------------------------------------------------------------------------
# Configuration (can be overridden via config.json)
# ---------------------------------------------------------------------------
CONFIG_PATH = "config.json"
_cfg = {}
if os.path.exists(CONFIG_PATH):
    with open(CONFIG_PATH) as f:
        _cfg = json.load(f)

INDEX_DIR      = _cfg.get("index_dir", "index_lsa")
RETRIEVAL_MODE = _cfg.get("mode", "hybrid")
K              = int(_cfg.get("k", 5))
MIN_COVERAGE   = float(_cfg.get("min_coverage", 0.45))
USE_RERANKER   = bool(_cfg.get("use_reranker", True))
USE_SECTION    = bool(_cfg.get("use_section_chunker", False))

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
app = FastAPI(
    title="NCERT Science RAG Tutor",
    description="Curriculum-grounded science tutor for CBSE/NCERT Grade 6-7. "
                "All components written from scratch (no LLM).",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],    # tighten for production
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Startup: load the index once
# ---------------------------------------------------------------------------
rag: RAG = None
reranker: Reranker = None
mcq_gen: MCQGenerator = None
grounding_checker: GroundingChecker = None
sessions: dict = {}       # session_id -> QueryProcessor

@app.on_event("startup")
def _startup():
    global rag, reranker, mcq_gen
    print(f"[startup] Loading index from '{INDEX_DIR}' ...")
    rag = RAG(INDEX_DIR)
    rag.load()
    print(f"[startup] {len(rag.chunks)} chunks loaded.")

    if USE_RERANKER:
        reranker = Reranker(rag.chunks, rag.embedder)
        print("[startup] Reranker ready.")

    mcq_gen = MCQGenerator(rag.chunks, rag.embedder)
    print("[startup] MCQ generator ready.")

    grounding_checker = GroundingChecker(rag.chunks)
    print("[startup] Grounding checker ready.")


def _get_session(session_id: Optional[str]) -> tuple:
    """Return (session_id, QueryProcessor) — create new session if needed."""
    if not session_id or session_id not in sessions:
        sid = session_id or str(uuid.uuid4())
        sessions[sid] = QueryProcessor(rag.chunks, rag.embedder)
        return sid, sessions[sid]
    return session_id, sessions[session_id]


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class AskRequest(BaseModel):
    question: str
    grade: Optional[str] = None          # "6" or "7"
    chapter: Optional[str] = None        # "ch03"
    mode: Optional[str] = None           # "dense" | "bm25" | "hybrid"
    k: Optional[int] = None
    session_id: Optional[str] = None
    adapt_grade: Optional[bool] = True   # apply grade adaptation to answer


class AskResponse(BaseModel):
    answer: str
    sources: list
    session_id: str
    question_type: str
    coverage: float
    grounding_score: float
    grounding_notice: str
    expanded_queries: list


class MCQRequest(BaseModel):
    grade: str                            # "6" or "7"
    chapter: Optional[str] = None
    n: Optional[int] = 5
    n_choices: Optional[int] = 4


class ShortAnswerRequest(BaseModel):
    grade: str
    chapter: Optional[str] = None
    n: Optional[int] = 5


class ReadabilityResponse(BaseModel):
    flesch_kincaid_grade: float
    flesch_reading_ease: float
    avg_sentence_len: float
    avg_syllables: float
    estimated_grade: int


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/health")
def health():
    if rag is None:
        raise HTTPException(503, "Index not loaded yet")
    return {"status": "ok", "chunks": len(rag.chunks), "index": INDEX_DIR,
            "mode": RETRIEVAL_MODE, "reranker": USE_RERANKER}


@app.get("/chapters")
def chapters():
    """List available (class, chapter) pairs."""
    seen = {}
    for c in rag.chunks:
        key = (c["class"], c["chapter"])
        if key not in seen:
            seen[key] = {"class": c["class"], "chapter": c["chapter"]}
    return sorted(seen.values(), key=lambda x: (x["class"], x["chapter"]))


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest):
    if rag is None:
        raise HTTPException(503, "Index not loaded")

    sid, qp = _get_session(req.session_id)
    q_type, expanded = qp.process(req.question)

    # Use the best expansion as the retrieval query
    retrieval_q = expanded[0]
    mode  = req.mode or RETRIEVAL_MODE
    k     = req.k    or K
    grade = req.grade

    # Retrieve
    hits = rag.retrieve(retrieval_q, k=k, cls=grade, chapter=req.chapter, mode=mode)

    # Optional: fuse results from top expansions
    if len(expanded) > 1 and q_type in ("why_how", "multi_concept"):
        from rag import rrf
        extra = rag.retrieve(expanded[1], k=k, cls=grade, chapter=req.chapter, mode=mode)
        # Deduplicate by id then pick top-k
        seen_ids = {c["id"] for c in hits}
        combined = hits + [c for c in extra if c["id"] not in seen_ids]
        hits = combined[:k]

    # Rerank
    if reranker is not None:
        hits = reranker.rerank(retrieval_q, hits, top_k=k)

    # Answer (extractive)
    from extractive import ExtractiveAnswerer
    if rag._extractive is None:
        rag._extractive = ExtractiveAnswerer(rag.chunks, rag.embedder, min_coverage=MIN_COVERAGE)
    rag._extractive.min_coverage = MIN_COVERAGE
    raw_answer = rag._extractive.answer(req.question, hits)

    # Coverage score for transparency
    cov = rag._extractive.coverage(req.question, hits)

    # Grade adaptation
    if req.adapt_grade and grade in ("6", "7"):
        answer = format_adapted_answer(raw_answer, int(grade))
    else:
        answer = raw_answer

    # Grounding verification (proposal requirement)
    g_result = None
    if grounding_checker is not None:
        g_result = grounding_checker.check(answer, hits)

    # Record exchange in session history
    qp.record(req.question, answer)

    # Build sources list
    seen_pages = set()
    sources = []
    for h in hits:
        key = (h["class"], h["chapter"], h["page"])
        if key not in seen_pages:
            seen_pages.add(key)
            sources.append({
                "class": h["class"],
                "chapter": h["chapter"],
                "page": h["page"],
                "section": h.get("section_title", ""),
            })

    return AskResponse(
        answer=answer,
        sources=sources,
        session_id=sid,
        question_type=q_type,
        coverage=round(cov, 4),
        grounding_score=round(g_result.grounding_score, 4) if g_result else 1.0,
        grounding_notice=g_result.notice if g_result else "",
        expanded_queries=expanded,
    )


@app.post("/mcq")
def generate_mcq(req: MCQRequest):
    if mcq_gen is None:
        raise HTTPException(503, "MCQ generator not ready")
    items = mcq_gen.generate_mcqs(
        grade=req.grade, chapter=req.chapter,
        n=req.n, n_choices=req.n_choices
    )
    if not items:
        raise HTTPException(404, f"No MCQs found for grade={req.grade} chapter={req.chapter}")
    return {"mcqs": items, "count": len(items)}


@app.post("/short_answer")
def generate_short_answer(req: ShortAnswerRequest):
    if mcq_gen is None:
        raise HTTPException(503, "MCQ generator not ready")
    items = mcq_gen.generate_short_answer(
        grade=req.grade, chapter=req.chapter, n=req.n
    )
    if not items:
        raise HTTPException(404, f"No questions found for grade={req.grade} chapter={req.chapter}")
    return {"questions": items, "count": len(items)}


@app.get("/readability", response_model=ReadabilityResponse)
def get_readability(text: str = Query(..., min_length=10)):
    r = readability(text)
    return ReadabilityResponse(**r)


@app.post("/session/reset")
def reset_session(session_id: str):
    if session_id in sessions:
        sessions[session_id].reset_history()
        return {"status": "reset", "session_id": session_id}
    raise HTTPException(404, "Session not found")
