"""
FastAPI Backend for NCERT Science RAG Tutor.

Features:
- Lifespan startup loading: RAG, Embedder, VectorStore, Reranker, GroundingChecker loaded ONCE.
- Server-side conversation history per session (capped at last 6 turns, anonymous session IDs).
- Threadpool execution for sync pipeline calls.
- Endpoints:
    POST /api/ask             -> Answering with curriculum grounding & citations
    POST /api/ask/stream      -> Server-Sent Events (status, token, done)
    POST /api/explain-simpler -> Student-friendly re-explanation of previous answer
    POST /api/practice        -> Textbook-grounded practice questions (MCQ, short answer, case-based)
    POST /api/test/start      -> Start chapter quiz without answers
    POST /api/test/submit     -> Grade chapter quiz with constructive feedback
    GET  /api/chapters        -> Available chapters from vector store metadata
    GET  /api/health          -> Service health & loaded chunk stats
"""
import asyncio
from contextlib import asynccontextmanager
import json
import os
import re
import sys
import uuid
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# Ensure project root and backend dir are in sys.path
BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BACKEND_DIR)
for p in [BACKEND_DIR, ROOT_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

load_dotenv(os.path.join(ROOT_DIR, ".env"))
load_dotenv(os.path.join(BACKEND_DIR, ".env"))

import llm
import prompt_builder
from extractive import ExtractiveAnswerer
from grade_adapt import format_adapted_answer
from grounding import GroundingChecker
from mcq_gen import MCQGenerator
from query_proc import QueryProcessor, is_follow_up
from rag import RAG
from reranker import Reranker

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
CONFIG_PATH = os.path.join(BACKEND_DIR, "config.json")
if not os.path.exists(CONFIG_PATH):
    CONFIG_PATH = os.path.join(ROOT_DIR, "config.json")

_cfg = {}
if os.path.exists(CONFIG_PATH):
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            _cfg = json.load(f)
    except Exception:
        pass

INDEX_DIR = os.environ.get("INDEX_DIR", _cfg.get("index_dir", "index_lsa"))
if not os.path.isabs(INDEX_DIR):
    if os.path.exists(os.path.join(ROOT_DIR, INDEX_DIR)):
        INDEX_DIR = os.path.join(ROOT_DIR, INDEX_DIR)
    elif os.path.exists(os.path.join(BACKEND_DIR, INDEX_DIR)):
        INDEX_DIR = os.path.join(BACKEND_DIR, INDEX_DIR)


RETRIEVAL_MODE = _cfg.get("mode", "hybrid")
K = int(_cfg.get("k", 5))
MIN_COVERAGE = float(_cfg.get("min_coverage", 0.50))
USE_RERANKER = bool(_cfg.get("use_reranker", True))
MAX_TURNS_PER_SESSION = 6

# Friendly chapter titles for NCERT Curiosity Science (Grade 6 & 7)
CHAPTER_TITLES = {
    ("6", "ch01"): "The Wonderful World of Science",
    ("6", "ch02"): "Diversity in the Living World",
    ("6", "ch03"): "Mindful Eating: A Path to a Healthy Body",
    ("6", "ch04"): "Exploring Magnets",
    ("6", "ch05"): "Measurement of Length and Motion",
    ("6", "ch06"): "Materials Around Us",
    ("6", "ch07"): "Temperature and its Measurement",
    ("6", "ch08"): "A Journey through States of Water",
    ("6", "ch09"): "Methods of Separation in Everyday Life",
    ("6", "ch10"): "Living Creatures: Exploring their Characteristics",
    ("6", "ch11"): "Nature's Treasures",
    ("6", "ch12"): "Beyond Earth",
    ("7", "ch01"): "The Ever-Evolving World of Science",
    ("7", "ch02"): "Exploring Science & Measurement",
    ("7", "ch03"): "Electricity: Circuits and their Components",
    ("7", "ch04"): "Acids, Bases and Substances",
    ("7", "ch05"): "Changes Around Us: Physical and Chemical",
    ("7", "ch06"): "Adolescence: A Stage of Growth and Change",
    ("7", "ch07"): "Heat and Temperature",
    ("7", "ch08"): "Motion and Time",
    ("7", "ch09"): "Life Processes in Animals",
    ("7", "ch10"): "Life Processes in Plants",
    ("7", "ch11"): "Light: Shadows and Reflections",
    ("7", "ch12"): "Earth, Moon, and the Sun",
}

# ---------------------------------------------------------------------------
# Global Session & Test Storage (in-memory)
# ---------------------------------------------------------------------------
# session_id -> {"history": [{"role": "user"|"assistant", "content": str}], "qp": QueryProcessor, "last_hits": list}
SESSIONS: Dict[str, Dict[str, Any]] = {}

# test_id -> {"grade": str, "chapter": str, "questions": list, "answers": dict, "explanations": dict}
ACTIVE_TESTS: Dict[str, Dict[str, Any]] = {}


def _get_or_create_session(session_id: Optional[str], rag_instance: RAG) -> tuple[str, Dict[str, Any]]:
    """Retrieve or initialize anonymous session state."""
    sid = session_id.strip() if session_id and session_id.strip() else str(uuid.uuid4())
    if sid not in SESSIONS:
        SESSIONS[sid] = {
            "history": [],
            "qp": QueryProcessor(rag_instance.chunks, rag_instance.embedder),
            "last_hits": [],
        }
    return sid, SESSIONS[sid]


def _append_session_turn(session_data: Dict[str, Any], user_msg: str, bot_msg: str):
    """Append a turn and prune older turns beyond MAX_TURNS_PER_SESSION."""
    history = session_data["history"]
    history.append({"role": "user", "content": user_msg})
    history.append({"role": "assistant", "content": bot_msg})
    # Keep only the last N complete turns (2 * MAX_TURNS_PER_SESSION messages)
    if len(history) > MAX_TURNS_PER_SESSION * 2:
        session_data["history"] = history[-MAX_TURNS_PER_SESSION * 2 :]


# ---------------------------------------------------------------------------
# Lifespan Context Manager (load once at startup)
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(application: FastAPI):
    print(f"[FastAPI Lifespan] Loading NCERT RAG from '{INDEX_DIR}' ...")
    rag = RAG(INDEX_DIR)
    await asyncio.to_thread(rag.load)
    print(f"[FastAPI Lifespan] Loaded {len(rag.chunks)} textbook chunks.")

    reranker = None
    if USE_RERANKER:
        reranker = await asyncio.to_thread(Reranker, rag.chunks, rag.embedder)
        print("[FastAPI Lifespan] Reranker initialized.")

    grounding_checker = await asyncio.to_thread(GroundingChecker, rag.chunks)
    print("[FastAPI Lifespan] Grounding checker initialized.")

    mcq_gen = await asyncio.to_thread(MCQGenerator, rag.chunks, rag.embedder)
    print("[FastAPI Lifespan] MCQ generator initialized.")

    application.state.rag = rag
    application.state.reranker = reranker
    application.state.grounding_checker = grounding_checker
    application.state.mcq_gen = mcq_gen

    yield

    print("[FastAPI Lifespan] Shutting down.")


# ---------------------------------------------------------------------------
# FastAPI App Initialization
# ---------------------------------------------------------------------------
app = FastAPI(
    title="NCERT Science RAG Tutor API",
    description="Backend API for CBSE/NCERT Grade 6-7 Science Tutor with Groq LLM and hybrid RAG",
    version="2.0.0",
    lifespan=lifespan,
)

# CORS middleware for local frontend dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------
class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, description="Question asked by the student")
    grade: Optional[str] = Field(None, description="Grade level ('6' or '7')")
    chapter: Optional[str] = Field(None, description="Chapter filter (e.g. 'ch01')")
    session_id: Optional[str] = Field(None, description="Anonymous session ID")


class SourceItem(BaseModel):
    chapter: str
    page: int
    cls: Optional[str] = None
    section: Optional[str] = ""
    snippet: str


class AskResponse(BaseModel):
    answer: str
    sources: List[SourceItem]
    grounded: bool
    limitation_message: Optional[str] = None
    session_id: str


class ExplainSimplerRequest(BaseModel):
    session_id: str = Field(..., description="Active session ID containing previous answer")
    text: Optional[str] = Field(None, description="Optional text override to simplify")


class ExplainSimplerResponse(BaseModel):
    answer: str
    session_id: str
    grounded: bool


class PracticeRequest(BaseModel):
    grade: str = Field(..., description="Grade '6' or '7'")
    chapter: str = Field(..., description="Chapter code e.g. 'ch01'")
    question_type: str = Field("mcq", description="'mcq', 'short_answer', or 'case_based'")
    n: int = Field(5, ge=1, le=20, description="Number of questions to generate (1 to 20)")


class PracticeItem(BaseModel):
    id: int
    question_type: str
    question: str
    options: Optional[List[str]] = None
    answer: str
    explanation: str


class PracticeResponse(BaseModel):
    grade: str
    chapter: str
    question_type: str
    count: int
    questions: List[PracticeItem]


class TestStartRequest(BaseModel):
    grade: str = Field(..., description="Grade '6' or '7'")
    chapter: str = Field(..., description="Chapter code e.g. 'ch01'")
    n: Optional[int] = Field(5, ge=1, le=20, description="Number of quiz questions (1 to 20)")


class TestQuestion(BaseModel):
    id: int
    question_type: str
    question: str
    options: Optional[List[str]] = None


class TestStartResponse(BaseModel):
    test_id: str
    grade: str
    chapter: str
    count: int
    questions: List[TestQuestion]


class TestSubmitRequest(BaseModel):
    test_id: str
    answers: Dict[str, str] = Field(..., description="Mapping of question id (as string) to student answer")


class TestQuestionResult(BaseModel):
    question_id: int
    question: str
    your_answer: str
    correct_answer: str
    is_correct: bool
    explanation: str


class TestSubmitResponse(BaseModel):
    test_id: str
    score: int
    total: int
    percentage: int
    feedback: str
    results: List[TestQuestionResult]


class GuidedLearnRequest(BaseModel):
    grade: str = Field(..., description="Grade '6' or '7'")
    chapter: str = Field(..., description="Chapter code e.g. 'ch01'")
    activity: str = Field("teach_chapter", description="Activity key: 'teach_chapter', 'explain_topic', 'give_examples', 'difficult_concept', 'practice', 'test'")
    topic: Optional[str] = Field(None, description="Optional topic or concept")
    style: Optional[str] = Field("simple", description="'simple', 'step_by_step', or 'detailed'")
    language: Optional[str] = Field("english", description="'english', 'hindi', or 'hinglish'")
    session_id: Optional[str] = Field(None, description="Anonymous session ID for multi-turn learning")


class GuidedLearnResponse(BaseModel):
    grade: str
    chapter: str
    chapter_name: str
    activity: str
    topic: Optional[str] = None
    style: str
    language: str
    title: str
    content: str
    sources: List[SourceItem]
    grounded: bool
    suggested_followups: List[str]
    session_id: str


# ---------------------------------------------------------------------------
# Helper Pipeline Functions
# ---------------------------------------------------------------------------
def _format_sources(hits: List[Dict[str, Any]]) -> List[SourceItem]:
    """Extract unique, clean source citation metadata with short snippets."""
    seen = set()
    sources = []
    for h in hits:
        key = (h["class"], h["chapter"], h["page"])
        if key not in seen:
            seen.add(key)
            snippet = h["text"].strip().replace("\n", " ")
            if len(snippet) > 180:
                snippet = snippet[:180] + "..."
            sources.append(
                SourceItem(
                    chapter=h["chapter"],
                    page=int(h["page"]),
                    cls=h["class"],
                    section=h.get("section_title", ""),
                    snippet=snippet,
                )
            )
    return sources


def _build_rag_messages(
    question: str,
    hits: List[Dict[str, Any]],
    grade: Optional[str],
    history: List[Dict[str, str]],
) -> List[Dict[str, str]]:
    """Build grounded chat prompt with history and retrieved textbook context."""
    context_blocks = []
    for h in hits:
        context_blocks.append(
            f'[Class {h["class"]} | {h["chapter"]} | p.{h["page"]}]\n{h["text"]}'
        )
    context_str = "\n\n".join(context_blocks)

    grade_hint = f"Grade {grade}" if grade else "Grade 6 or 7"
    system_msg = (
        f"You are a warm, encouraging, curriculum-grounded AI Science Tutor for CBSE/NCERT {grade_hint} students.\n"
        "Guidelines:\n"
        "1. Answer using ONLY the textbook passages provided below. Use simple language that a 11-13 year old student understands.\n"
        "2. Cite textbook sources inline where relevant, for example: [Class 6 | ch03 | p.4].\n"
        "3. Highlight key scientific terms in bold and explain them gently with everyday examples if helpful.\n"
        "4. If the textbook passages do NOT provide sufficient information to answer the question, politely explain that "
        "this concept is not in the textbook, rather than guessing."
    )

    messages = [{"role": "system", "content": system_msg}]

    # Include recent conversation turns for context
    for turn in history[-4:]:
        messages.append({"role": turn["role"], "content": turn["content"]})

    user_content = f"Textbook Context:\n{context_str}\n\nStudent's Question: {question}\n\nAnswer:"
    messages.append({"role": "user", "content": user_content})
    return messages


def _clean_query_for_coverage(q: str) -> str:
    """Strip conversational wrappers and application descriptors so meta-words don't dilute science coverage."""
    # 1. Remove leading conversational phrases
    clean = re.sub(
        r"^(?:can you (?:please )?(?:give|tell|explain|show|describe)(?: me)?(?: an?)?(?: everyday)?(?: real[- ]world)?(?: example(?: of)?)?(?: of this)?(?::)?|"
        r"give (?:me )?(?:an? )?(?:everyday )?(?:real[- ]world )?(?:example(?: of)?)?(?: of this)?(?::)?|"
        r"explain (?:this )?(?:simpler|more|further)|"
        r"what (?:is|are) an? example of|"
        r"tell me more about|"
        r"what do you mean by)\s*",
        "",
        q,
        flags=re.I,
    )
    # 2. Extract quotes if user quoted a snippet
    quoted = re.findall(r'"([^"]+)"|\'([^\']+)\'', clean)
    if quoted:
        inner = " ".join([g[0] or g[1] for g in quoted if g[0] or g[1]])
        if len(inner.split()) >= 2:
            clean = inner

    # 3. Strip inquiry descriptor prefixes like 'everyday example of', 'real-world examples of', 'daily life uses of'
    clean = re.sub(
        r"\b(?:everyday|real[- ]world|real[- ]life|daily[- ]life|daily|practical)\s+(?:example|examples|use|uses|application|applications|illustration|illustrations)?\s*(?:of|in)?\b",
        " ",
        clean,
        flags=re.I,
    )
    clean = re.sub(
        r"\b(?:example|examples|use|uses|application|applications)\s+(?:of|for)\b",
        " ",
        clean,
        flags=re.I,
    )
    clean = re.sub(r"[*_~`]", " ", clean)
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean or q


# ---------------------------------------------------------------------------
# API Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/health")
def health(request: Request):
    """Health check endpoint with loaded vector store stats."""
    rag: RAG = getattr(request.app.state, "rag", None)
    if rag is None:
        raise HTTPException(status_code=503, detail="RAG system not initialized")
    return {
        "status": "ok",
        "chunks": len(rag.chunks),
        "index_dir": INDEX_DIR,
        "retrieval_mode": RETRIEVAL_MODE,
        "reranker_enabled": USE_RERANKER,
        "groq_model": llm.get_groq_model(),
    }


@app.get("/api/chapters")
def get_chapters(grade: Optional[str] = Query(None, description="Optional class filter: '6' or '7'")):
    """List available textbook chapters with friendly display names."""
    rag: RAG = app.state.rag
    seen = {}
    for c in rag.chunks:
        cls_val = c["class"]
        ch_val = c["chapter"]
        if grade and cls_val != grade:
            continue
        key = (cls_val, ch_val)
        if key not in seen:
            name = CHAPTER_TITLES.get(key, f"Chapter {ch_val.replace('ch', '')}")
            seen[key] = {
                "class": cls_val,
                "chapter": ch_val,
                "name": name,
                "display": f"Class {cls_val} - {name} ({ch_val})",
            }
    return sorted(list(seen.values()), key=lambda x: (x["class"], x["chapter"]))


@app.post("/api/ask", response_model=AskResponse)
async def ask(req: AskRequest):
    """Answering endpoint with retrieval, reranking, out-of-scope check, Groq LLM, and grounding verification."""
    rag: RAG = app.state.rag
    reranker: Optional[Reranker] = app.state.reranker
    grounding_checker: GroundingChecker = app.state.grounding_checker

    sid, sdata = _get_or_create_session(req.session_id, rag)
    qp: QueryProcessor = sdata["qp"]

    # Process query
    q_type, expanded = await asyncio.to_thread(qp.process, req.question)
    retrieval_q = expanded[0] if expanded else req.question
    retrieval_text = _clean_query_for_coverage(retrieval_q)

    # Retrieve hits
    hits = await asyncio.to_thread(
        rag.retrieve, retrieval_text, k=K, cls=req.grade, chapter=req.chapter, mode=RETRIEVAL_MODE
    )
    if not hits and retrieval_text != retrieval_q:
        hits = await asyncio.to_thread(
            rag.retrieve, retrieval_q, k=K, cls=req.grade, chapter=req.chapter, mode=RETRIEVAL_MODE
        )

    # Optional multi-expansion fusion for complex queries
    if len(expanded) > 1 and q_type in ("why_how", "multi_concept"):
        extra = await asyncio.to_thread(
            rag.retrieve, expanded[1], k=K, cls=req.grade, chapter=req.chapter, mode=RETRIEVAL_MODE
        )
        seen_ids = {c["id"] for c in hits}
        hits = (hits + [c for c in extra if c["id"] not in seen_ids])[:K]

    # Rerank
    if reranker is not None and hits:
        hits = await asyncio.to_thread(reranker.rerank, retrieval_text, hits, top_k=K)

    sdata["last_hits"] = hits

    # Check coverage / out-of-scope
    if rag._extractive is None:
        rag._extractive = ExtractiveAnswerer(rag.chunks, rag.embedder, min_coverage=MIN_COVERAGE)
    
    coverage_text = _clean_query_for_coverage(retrieval_q)
    cov = await asyncio.to_thread(rag._extractive.coverage, coverage_text, hits)

    # If it is a follow-up or example on previous topic and new hits missed, check previous turn hits
    if cov < MIN_COVERAGE and sdata.get("last_hits") and is_follow_up(req.question):
        cov_history = await asyncio.to_thread(rag._extractive.coverage, coverage_text, sdata["last_hits"])
        if cov_history >= MIN_COVERAGE or cov_history > cov:
            hits = sdata["last_hits"]
            cov = max(cov, cov_history)

    if cov < MIN_COVERAGE:
        limitation_msg = (
            f"I could not find a good answer to this in the Grade 6-7 NCERT science curriculum "
            f"(match confidence {cov:.2f}). Please rephrase your question or ask your teacher."
        )
        _append_session_turn(sdata, req.question, limitation_msg)
        return AskResponse(
            answer=limitation_msg,
            sources=[],
            grounded=False,
            limitation_message=limitation_msg,
            session_id=sid,
        )

    # In-scope: Generate answer via Groq LLM
    sources = _format_sources(hits)
    messages = _build_rag_messages(req.question, hits, req.grade, sdata["history"])

    try:
        raw_answer = await asyncio.to_thread(llm.generate, messages, temperature=0.2, max_tokens=1024)
    except Exception as e:
        # Fallback to extractive answerer if LLM call fails
        raw_answer = await asyncio.to_thread(rag._extractive.answer, req.question, hits)

    # Verify grounding
    g_result = await asyncio.to_thread(grounding_checker.check, raw_answer, hits)
    is_grounded = bool(g_result and g_result.grounding_score >= 0.70)

    # Grade adaptation formatting if requested
    target_grade = int(req.grade) if req.grade in ("6", "7") else 6
    final_answer = format_adapted_answer(raw_answer, target_grade)

    _append_session_turn(sdata, req.question, final_answer)

    return AskResponse(
        answer=final_answer,
        sources=sources,
        grounded=is_grounded,
        limitation_message=None,
        session_id=sid,
    )


@app.post("/api/ask/stream")
async def ask_stream(req: AskRequest):
    """
    Streaming endpoint via Server-Sent Events (SSE).
    Events emitted:
      1. event: status -> {"status": "searching"}
      2. event: status -> {"status": "writing"}
      3. event: token  -> {"token": "chunk"}
      4. event: status -> {"status": "verifying"}
      5. event: done   -> {"answer": "...", "sources": [...], "grounded": bool, "limitation_message": ..., "session_id": ...}
    """
    rag: RAG = app.state.rag
    reranker: Optional[Reranker] = app.state.reranker
    grounding_checker: GroundingChecker = app.state.grounding_checker

    sid, sdata = _get_or_create_session(req.session_id, rag)
    qp: QueryProcessor = sdata["qp"]

    async def event_generator():
        # Event 1: searching status
        yield f"event: status\ndata: {json.dumps({'status': 'searching'})}\n\n"

        # Retrieval & rerank in threadpool
        q_type, expanded = await asyncio.to_thread(qp.process, req.question)
        retrieval_q = expanded[0] if expanded else req.question
        retrieval_text = _clean_query_for_coverage(retrieval_q)

        hits = await asyncio.to_thread(
            rag.retrieve, retrieval_text, k=K, cls=req.grade, chapter=req.chapter, mode=RETRIEVAL_MODE
        )
        if not hits and retrieval_text != retrieval_q:
            hits = await asyncio.to_thread(
                rag.retrieve, retrieval_q, k=K, cls=req.grade, chapter=req.chapter, mode=RETRIEVAL_MODE
            )

        if len(expanded) > 1 and q_type in ("why_how", "multi_concept"):
            extra = await asyncio.to_thread(
                rag.retrieve, expanded[1], k=K, cls=req.grade, chapter=req.chapter, mode=RETRIEVAL_MODE
            )
            seen_ids = {c["id"] for c in hits}
            hits = (hits + [c for c in extra if c["id"] not in seen_ids])[:K]

        if reranker is not None and hits:
            hits = await asyncio.to_thread(reranker.rerank, retrieval_text, hits, top_k=K)

        sdata["last_hits"] = hits

        # Check coverage
        if rag._extractive is None:
            rag._extractive = ExtractiveAnswerer(rag.chunks, rag.embedder, min_coverage=MIN_COVERAGE)

        coverage_text = _clean_query_for_coverage(retrieval_q)
        cov = await asyncio.to_thread(rag._extractive.coverage, coverage_text, hits)

        # If it is a follow-up or example on previous topic and new hits missed, check previous turn hits
        if cov < MIN_COVERAGE and sdata.get("last_hits") and is_follow_up(req.question):
            cov_history = await asyncio.to_thread(rag._extractive.coverage, coverage_text, sdata["last_hits"])
            if cov_history >= MIN_COVERAGE or cov_history > cov:
                hits = sdata["last_hits"]
                cov = max(cov, cov_history)

        if cov < MIN_COVERAGE:
            limitation_msg = (
                f"I could not find a good answer to this in the Grade 6-7 NCERT science curriculum "
                f"(match confidence {cov:.2f}). Please rephrase your question or ask your teacher."
            )
            yield f"event: token\ndata: {json.dumps({'token': limitation_msg})}\n\n"
            done_payload = {
                "answer": limitation_msg,
                "sources": [],
                "grounded": False,
                "limitation_message": limitation_msg,
                "session_id": sid,
            }
            yield f"event: done\ndata: {json.dumps(done_payload)}\n\n"
            _append_session_turn(sdata, req.question, limitation_msg)
            return

        # Event 2: writing status
        yield f"event: status\ndata: {json.dumps({'status': 'writing'})}\n\n"

        sources = _format_sources(hits)
        messages = _build_rag_messages(req.question, hits, req.grade, sdata["history"])

        # Stream tokens from Groq
        full_tokens = []
        try:
            for token in llm.stream_generate(messages, temperature=0.2, max_tokens=1024):
                full_tokens.append(token)
                yield f"event: token\ndata: {json.dumps({'token': token})}\n\n"
                await asyncio.sleep(0.005)
        except Exception:
            # Fallback text if stream fails mid-way
            fallback_text = await asyncio.to_thread(rag._extractive.answer, req.question, hits)
            full_tokens = [fallback_text]
            yield f"event: token\ndata: {json.dumps({'token': fallback_text})}\n\n"

        full_answer = "".join(full_tokens)

        # Event 3: verifying status
        yield f"event: status\ndata: {json.dumps({'status': 'verifying'})}\n\n"

        g_result = await asyncio.to_thread(grounding_checker.check, full_answer, hits)
        is_grounded = bool(g_result and g_result.grounding_score >= 0.70)

        # Grade adaptation
        target_grade = int(req.grade) if req.grade in ("6", "7") else 6
        adapted_answer = format_adapted_answer(full_answer, target_grade)

        done_payload = {
            "answer": adapted_answer,
            "sources": [s.model_dump() for s in sources],
            "grounded": is_grounded,
            "limitation_message": None,
            "session_id": sid,
        }
        yield f"event: done\ndata: {json.dumps(done_payload)}\n\n"
        _append_session_turn(sdata, req.question, adapted_answer)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/explain-simpler", response_model=ExplainSimplerResponse)
async def explain_simpler(req: ExplainSimplerRequest):
    """Re-explain the previous answer using simpler language and an everyday analogy."""
    rag: RAG = app.state.rag
    grounding_checker: GroundingChecker = app.state.grounding_checker

    sid, sdata = _get_or_create_session(req.session_id, rag)
    base_text = req.text

    if not base_text:
        # Pull last assistant response from session history
        history = sdata["history"]
        for turn in reversed(history):
            if turn["role"] == "assistant":
                base_text = turn["content"]
                break

    if not base_text:
        raise HTTPException(
            status_code=400,
            detail="No previous explanation found in this session. Please provide text to explain.",
        )

    prompt = (
        "You are an encouraging tutor helping a 6th grade CBSE student.\n"
        "Please explain the science concept below in simpler words. "
        "Use very easy vocabulary, short sentences, and a fun, everyday analogy (like cooking, playing, or home life).\n\n"
        f"Original explanation:\n{base_text}\n\n"
        "Simpler explanation:"
    )

    try:
        simpler_answer = await asyncio.to_thread(
            llm.generate, prompt, temperature=0.3, max_tokens=600
        )
    except Exception as e:
        simpler_answer = format_adapted_answer(base_text, 6)

    # Check grounding against last hits if present
    is_grounded = True
    if sdata["last_hits"]:
        g_result = await asyncio.to_thread(grounding_checker.check, simpler_answer, sdata["last_hits"])
        is_grounded = bool(g_result and g_result.grounding_score >= 0.65)

    _append_session_turn(sdata, "Explain simpler", simpler_answer)

    return ExplainSimplerResponse(
        answer=simpler_answer,
        session_id=sid,
        grounded=is_grounded,
    )


@app.post("/api/practice", response_model=PracticeResponse)
async def practice(req: PracticeRequest):
    """Generate textbook-grounded practice questions (MCQ, short answer, or case-based)."""
    rag: RAG = app.state.rag
    mcq_gen: MCQGenerator = app.state.mcq_gen

    # Gather chapter chunks
    chapter_chunks = [
        c for c in rag.chunks if c["class"] == req.grade and c["chapter"] == req.chapter
    ]
    if not chapter_chunks:
        raise HTTPException(
            status_code=404,
            detail=f"No textbook content found for Class {req.grade} Chapter {req.chapter}",
        )

    # Fast offline fallback for MCQs via cloze deletion
    if req.question_type == "mcq" and not os.environ.get("GROQ_API_KEY"):
        cloze_items = await asyncio.to_thread(
            mcq_gen.generate_mcqs, grade=req.grade, chapter=req.chapter, n=req.n
        )
        questions = []
        for i, item in enumerate(cloze_items, 1):
            questions.append(
                PracticeItem(
                    id=i,
                    question_type="mcq",
                    question=item["question"],
                    options=item["choices"],
                    answer=item["answer"],
                    explanation=f"Found on page {item.get('page', '?')} of chapter {req.chapter}.",
                )
            )
        return PracticeResponse(
            grade=req.grade,
            chapter=req.chapter,
            question_type="mcq",
            count=len(questions),
            questions=questions,
        )

    # Rich LLM-based generation grounded in chapter excerpts
    context_text = "\n\n".join(c["text"] for c in chapter_chunks[:8])
    prompt = (
        f"You are a teacher creating textbook-grounded practice questions for CBSE Class {req.grade} Science.\n"
        f"Question type: {req.question_type.upper()}\n"
        f"Number of questions: {req.n}\n\n"
        f"Textbook Context for {req.chapter}:\n{context_text[:3000]}\n\n"
        "Generate realistic questions appropriate for 11-13 year olds. Output ONLY a valid JSON list of objects matching this exact structure:\n"
        "[\n"
        "  {\n"
        "    \"id\": 1,\n"
        "    \"question_type\": \"mcq\" or \"short_answer\" or \"case_based\",\n"
        "    \"question\": \"Question text here\",\n"
        "    \"options\": [\"Option A\", \"Option B\", \"Option C\", \"Option D\"] (include only for mcq, else null),\n"
        "    \"answer\": \"Correct answer text\",\n"
        "    \"explanation\": \"Clear, step-by-step textbook explanation\"\n"
        "  }\n"
        "]\n"
        "Do not include markdown code fences or other commentary."
    )

    try:
        practice_tokens = min(4096, max(1200, 250 * req.n + 300))
        raw_json = await asyncio.to_thread(llm.generate, prompt, temperature=0.35, max_tokens=practice_tokens)
        # Clean json fences if returned
        cleaned = re.sub(r"^```(?:json)?|```$", "", raw_json.strip()).strip()
        data = json.loads(cleaned)
        items = [PracticeItem(**item) for item in data[: req.n]]
    except Exception:
        # Fallback to cloze MCQ generator
        cloze_items = await asyncio.to_thread(
            mcq_gen.generate_mcqs, grade=req.grade, chapter=req.chapter, n=req.n
        )
        items = []
        for i, item in enumerate(cloze_items, 1):
            items.append(
                PracticeItem(
                    id=i,
                    question_type="mcq",
                    question=item["question"],
                    options=item["choices"],
                    answer=item["answer"],
                    explanation=f"Grounded in textbook page {item.get('page', '?')}.",
                )
            )

    return PracticeResponse(
        grade=req.grade,
        chapter=req.chapter,
        question_type=req.question_type,
        count=len(items),
        questions=items,
    )


@app.post("/api/test/start", response_model=TestStartResponse)
async def test_start(req: TestStartRequest):
    """Start an interactive chapter quiz. Returns questions without answers."""
    rag: RAG = app.state.rag
    mcq_gen: MCQGenerator = app.state.mcq_gen

    chapter_chunks = [
        c for c in rag.chunks if c["class"] == req.grade and c["chapter"] == req.chapter
    ]
    if not chapter_chunks:
        raise HTTPException(
            status_code=404,
            detail=f"No textbook content found for Class {req.grade} Chapter {req.chapter}",
        )

    test_id = f"test_{uuid.uuid4().hex[:10]}"
    n_questions = req.n or 5

    # Generate quiz questions
    context_text = "\n\n".join(c["text"] for c in chapter_chunks[:8])
    n_mcq = max(1, int(round(n_questions * 0.6)))
    n_short = max(0, n_questions - n_mcq)
    mix_desc = f"Mix {n_mcq} multiple-choice questions (MCQs)" + (f" and {n_short} short conceptual questions.\n" if n_short > 0 else ".\n")
    prompt = (
        f"Create a balanced {n_questions}-question chapter quiz for CBSE Class {req.grade} Science ({req.chapter}).\n"
        f"{mix_desc}"
        f"Context:\n{context_text[:3000]}\n\n"
        "Return ONLY a JSON list with this schema:\n"
        "[\n"
        "  {\n"
        "    \"id\": 1,\n"
        "    \"question_type\": \"mcq\" or \"short_answer\",\n"
        "    \"question\": \"Question text\",\n"
        "    \"options\": [\"A. ...\", \"B. ...\", \"C. ...\", \"D. ...\"] (null for short_answer),\n"
        "    \"answer\": \"Correct answer string\",\n"
        "    \"explanation\": \"Brief explanation of why it is correct\"\n"
        "  }\n"
        "]"
    )

    answers_map = {}
    explanations_map = {}
    quiz_questions = []

    try:
        quiz_tokens = min(4096, max(1200, 220 * n_questions + 300))
        raw_json = await asyncio.to_thread(llm.generate, prompt, temperature=0.3, max_tokens=quiz_tokens)
        cleaned = re.sub(r"^```(?:json)?|```$", "", raw_json.strip()).strip()
        data = json.loads(cleaned)
        for q in data[:n_questions]:
            qid = int(q["id"])
            answers_map[str(qid)] = str(q["answer"]).strip()
            explanations_map[str(qid)] = str(q.get("explanation", "")).strip()
            quiz_questions.append(
                TestQuestion(
                    id=qid,
                    question_type=q.get("question_type", "mcq"),
                    question=q["question"],
                    options=q.get("options"),
                )
            )
    except Exception:
        # Fallback to offline MCQs
        mcq_items = await asyncio.to_thread(
            mcq_gen.generate_mcqs, grade=req.grade, chapter=req.chapter, n=n_questions
        )
        for i, item in enumerate(mcq_items, 1):
            answers_map[str(i)] = item["answer"]
            explanations_map[str(i)] = f"Textbook page {item.get('page', '?')}"
            quiz_questions.append(
                TestQuestion(
                    id=i,
                    question_type="mcq",
                    question=item["question"],
                    options=item["choices"],
                )
            )

    # Store in active tests
    ACTIVE_TESTS[test_id] = {
        "grade": req.grade,
        "chapter": req.chapter,
        "questions": [q.model_dump() for q in quiz_questions],
        "answers": answers_map,
        "explanations": explanations_map,
    }

    return TestStartResponse(
        test_id=test_id,
        grade=req.grade,
        chapter=req.chapter,
        count=len(quiz_questions),
        questions=quiz_questions,
    )


@app.post("/api/test/submit", response_model=TestSubmitResponse)
async def test_submit(req: TestSubmitRequest):
    """Evaluate student's quiz submission and provide supportive feedback."""
    test_data = ACTIVE_TESTS.get(req.test_id)
    if not test_data:
        raise HTTPException(status_code=404, detail="Test session not found or expired")

    answers_map = test_data["answers"]
    explanations_map = test_data["explanations"]
    questions_list = test_data["questions"]

    results = []
    score = 0

    for q in questions_list:
        qid_str = str(q["id"])
        correct_ans = answers_map.get(qid_str, "").strip()
        user_ans = str(req.answers.get(qid_str, "")).strip()
        explanation = explanations_map.get(qid_str, "")

        is_correct = False
        if q["question_type"] == "mcq":
            # Check match by exact string, option letter (e.g. 'A'), or content
            c_norm = correct_ans.lower()
            u_norm = user_ans.lower()
            if u_norm == c_norm or (len(u_norm) == 1 and c_norm.startswith(u_norm)):
                is_correct = True
            elif u_norm in c_norm or c_norm in u_norm:
                is_correct = True
        else:
            # Semantic / keyword overlap for short answer
            from textproc import analyze
            u_terms = set(analyze(user_ans))
            c_terms = set(analyze(correct_ans))
            overlap = len(u_terms & c_terms) / max(1, len(c_terms))
            is_correct = overlap >= 0.45

        if is_correct:
            score += 1

        results.append(
            TestQuestionResult(
                question_id=q["id"],
                question=q["question"],
                your_answer=user_ans,
                correct_answer=correct_ans,
                is_correct=is_correct,
                explanation=explanation,
            )
        )

    total = max(1, len(questions_list))
    percentage = round((score / total) * 100)

    # Generate supportive feedback
    if percentage >= 80:
        feedback = f"🌟 Fantastic job! You scored {score}/{total} ({percentage}%). You have mastered the core concepts of this chapter!"
    elif percentage >= 60:
        feedback = f"👍 Good effort! You scored {score}/{total} ({percentage}%). Review the questions you missed below to solidify your understanding."
    else:
        feedback = f"🌱 Keep going! You scored {score}/{total} ({percentage}%). Take a look at the explanations and feel free to ask me to explain any difficult topic!"

    return TestSubmitResponse(
        test_id=req.test_id,
        score=score,
        total=total,
        percentage=percentage,
        feedback=feedback,
        results=results,
    )


# ---------------------------------------------------------------------------
# Prompt-Free Guided Learning ('Help Me Learn') Endpoints
# ---------------------------------------------------------------------------
def _prepare_guided_learn_context(rag: RAG, reranker: Optional[Reranker], req: GuidedLearnRequest):
    """Validate selections and retrieve comprehensive chapter or focused topic passages."""
    if req.grade not in ("6", "7"):
        raise HTTPException(status_code=400, detail="Invalid grade. Must be '6' or '7'.")

    chapter_chunks = [
        c for c in rag.chunks if c["class"] == req.grade and c["chapter"] == req.chapter
    ]
    if not chapter_chunks:
        raise HTTPException(
            status_code=404,
            detail=f"No textbook content found for Class {req.grade} Chapter {req.chapter}",
        )

    ch_name = CHAPTER_TITLES.get((req.grade, req.chapter), f"Chapter {req.chapter.replace('ch', '')}")
    clean_topic = prompt_builder.sanitize_topic(req.topic)
    style = req.style if req.style in prompt_builder.SUPPORTED_STYLES else "simple"
    lang = req.language if req.language in prompt_builder.SUPPORTED_LANGUAGES else "english"
    activity = req.activity if req.activity in prompt_builder.SUPPORTED_ACTIVITIES else "teach_chapter"

    sorted_chunks = sorted(chapter_chunks, key=lambda x: (x.get("page", 0), x.get("id", 0)))

    if activity == "teach_chapter":
        total = len(sorted_chunks)
        if total <= 12:
            hits = list(sorted_chunks)
        else:
            indices = [int(i * (total - 1) / 9) for i in range(10)]
            seen = set()
            hits = []
            for idx in indices:
                if idx not in seen and idx < total:
                    seen.add(idx)
                    hits.append(sorted_chunks[idx])

        if clean_topic:
            topic_hits = rag.retrieve(clean_topic, k=4, cls=req.grade, chapter=req.chapter, mode=RETRIEVAL_MODE)
            seen_ids = {c["id"] for c in hits}
            for th in topic_hits:
                if th["id"] not in seen_ids:
                    hits.append(th)
                    seen_ids.add(th["id"])
    else:
        query_text = clean_topic or ch_name
        if activity == "give_examples":
            search_query = f"{query_text} example activity observe everyday life"
        elif activity == "difficult_concept":
            search_query = f"{query_text} explanation why how principle define"
        else:
            search_query = f"{query_text} concept definition"

        hits = rag.retrieve(search_query, k=8, cls=req.grade, chapter=req.chapter, mode=RETRIEVAL_MODE)
        if reranker is not None and hits:
            hits = reranker.rerank(search_query, hits, top_k=6)
        if not hits:
            hits = sorted_chunks[:6]

    return ch_name, clean_topic, style, lang, activity, hits


@app.post("/api/guided-learn", response_model=GuidedLearnResponse)
async def guided_learn(req: GuidedLearnRequest):
    """
    Prompt-Free Guided Learning Assistant ('Help Me Learn').
    Automatically builds instructions from student selections,
    retrieves curriculum passages with comprehensive chapter or topic coverage,
    generates grounded structured lessons, verifies claims, and offers follow-up actions.
    """
    rag: RAG = app.state.rag
    reranker: Optional[Reranker] = app.state.reranker
    grounding_checker: GroundingChecker = app.state.grounding_checker

    ch_name, clean_topic, style, lang, activity, hits = await asyncio.to_thread(
        _prepare_guided_learn_context, rag, reranker, req
    )

    sid, sdata = _get_or_create_session(req.session_id, rag)
    sdata["last_hits"] = hits
    sources = _format_sources(hits)

    messages = prompt_builder.build_guided_messages(
        grade=req.grade,
        chapter=req.chapter,
        chapter_title=ch_name,
        activity=activity,
        topic=clean_topic,
        style=style,
        language=lang,
        context_chunks=hits,
    )

    try:
        raw_content = await asyncio.to_thread(llm.generate, messages, temperature=0.3, max_tokens=2048)
    except Exception:
        raw_content = prompt_builder.build_extractive_guided_lesson(
            grade=req.grade,
            chapter=req.chapter,
            chapter_title=ch_name,
            activity=activity,
            topic=clean_topic,
            chunks=hits,
        )

    g_result = await asyncio.to_thread(grounding_checker.check, raw_content, hits)
    is_grounded = bool(g_result and g_result.grounding_score >= 0.70)

    title = f"{ch_name}" + (f": {clean_topic}" if clean_topic else "")
    suggested = prompt_builder.get_suggested_followups(activity)

    _append_session_turn(sdata, f"Help Me Learn: {title} ({activity})", raw_content)

    return GuidedLearnResponse(
        grade=req.grade,
        chapter=req.chapter,
        chapter_name=ch_name,
        activity=activity,
        topic=clean_topic,
        style=style,
        language=lang,
        title=title,
        content=raw_content,
        sources=sources,
        grounded=is_grounded,
        suggested_followups=suggested,
        session_id=sid,
    )


@app.post("/api/guided-learn/stream")
async def guided_learn_stream(req: GuidedLearnRequest):
    """
    Streaming endpoint for Guided Learning Assistant via Server-Sent Events (SSE).
    """
    rag: RAG = app.state.rag
    reranker: Optional[Reranker] = app.state.reranker
    grounding_checker: GroundingChecker = app.state.grounding_checker

    ch_name, clean_topic, style, lang, activity, hits = await asyncio.to_thread(
        _prepare_guided_learn_context, rag, reranker, req
    )

    sid, sdata = _get_or_create_session(req.session_id, rag)
    sdata["last_hits"] = hits
    sources = _format_sources(hits)

    messages = prompt_builder.build_guided_messages(
        grade=req.grade,
        chapter=req.chapter,
        chapter_title=ch_name,
        activity=activity,
        topic=clean_topic,
        style=style,
        language=lang,
        context_chunks=hits,
    )

    async def event_generator():
        yield f"event: status\ndata: {json.dumps({'status': 'searching'})}\n\n"
        await asyncio.sleep(0.05)

        yield f"event: status\ndata: {json.dumps({'status': 'writing'})}\n\n"
        accumulated = []

        try:
            for token in llm.stream_generate(messages, temperature=0.3, max_tokens=2048):
                accumulated.append(token)
                yield f"event: token\ndata: {json.dumps({'token': token})}\n\n"
            full_content = "".join(accumulated)
        except Exception:
            full_content = prompt_builder.build_extractive_guided_lesson(
                grade=req.grade,
                chapter=req.chapter,
                chapter_title=ch_name,
                activity=activity,
                topic=clean_topic,
                chunks=hits,
            )
            for word in full_content.split(" "):
                yield f"event: token\ndata: {json.dumps({'token': word + ' '})}\n\n"
                await asyncio.sleep(0.01)

        yield f"event: status\ndata: {json.dumps({'status': 'verifying'})}\n\n"
        g_result = await asyncio.to_thread(grounding_checker.check, full_content, hits)
        is_grounded = bool(g_result and g_result.grounding_score >= 0.70)

        title = f"{ch_name}" + (f": {clean_topic}" if clean_topic else "")
        suggested = prompt_builder.get_suggested_followups(activity)
        _append_session_turn(sdata, f"Help Me Learn: {title} ({activity})", full_content)

        done_payload = {
            "grade": req.grade,
            "chapter": req.chapter,
            "chapter_name": ch_name,
            "activity": activity,
            "topic": clean_topic,
            "style": style,
            "language": lang,
            "title": title,
            "content": full_content,
            "sources": [s.model_dump() for s in sources],
            "grounded": is_grounded,
            "suggested_followups": suggested,
            "session_id": sid,
        }
        yield f"event: done\ndata: {json.dumps(done_payload)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ---------------------------------------------------------------------------
# Single-Service Deployment: Serve Built React SPA from FastAPI
# ---------------------------------------------------------------------------
FRONTEND_DIST = os.path.join(ROOT_DIR, "frontend", "dist")
if os.path.exists(FRONTEND_DIST):
    assets_dir = os.path.join(FRONTEND_DIST, "assets")
    if os.path.exists(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path.startswith("api"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        file_path = os.path.join(FRONTEND_DIST, full_path)
        if full_path and os.path.isfile(file_path):
            return FileResponse(file_path)
        index_file = os.path.join(FRONTEND_DIST, "index.html")
        if os.path.exists(index_file):
            return FileResponse(index_file)
        raise HTTPException(status_code=404, detail="Frontend index.html not found")
