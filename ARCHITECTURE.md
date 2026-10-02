# NCERT Science RAG Tutor — Architecture & Design Document

## Project Identity

| Field | Value |
|---|---|
| Title | Curriculum-Grounded AI Science Tutor (RAG) |
| Programme | B.Tech CSE (Data Science), UPES |
| Mentor | Dr. Neeraj Chugh |
| Scope | CBSE/NCERT Grade 6 & 7 Science (24 chapters, ~435 pages) |
| Constraint | **No LLM, no LangChain/LlamaIndex.** Allowed libraries: `pymupdf`, `numpy`, `requests`, `sentence-transformers` (baseline only). |

---

## 1. System Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        NCERT Science RAG Pipeline                           │
│                                                                             │
│  ┌──────────┐    ┌──────────┐    ┌──────────────┐    ┌───────────────────┐ │
│  │  PDF     │    │ Chunker  │    │  Embedder    │    │   Vector Store    │ │
│  │ Loader   │───▶│ (page or │───▶│  LSA or BGE  │───▶│  numpy cosine     │ │
│  │(PyMuPDF) │    │ section) │    │  (from-      │    │  similarity       │ │
│  └──────────┘    └──────────┘    │  scratch)    │    └───────────────────┘ │
│       │                          └──────────────┘              │            │
│  Text repair:                                                   │            │
│  - Ligature joins                   ┌───────────┐             │            │
│  - Glued-word splits                │   BM25    │─────────────┤            │
│  - Header/footer strip              │(from-     │             │            │
│  - Sentence spacing fix             │ scratch)  │             │            │
│                                     └───────────┘             │            │
│                                           │                   │            │
│                                    ┌──────▼───────────────────▼──────┐     │
│                                    │   Hybrid Retriever (RRF fusion)  │     │
│                                    │   dense + BM25 → ranked list     │     │
│                                    └──────────────────────────────────┘     │
│                                                      │                      │
│                                          ┌───────────▼────────────┐         │
│              ┌────────────────┐          │  From-Scratch Reranker │         │
│              │  Query Proc.   │          │  6 lexical+semantic     │         │
│              │  - Classify    │─────────▶│  features, no BERT      │         │
│              │  - Expand      │          └───────────┬────────────┘         │
│              │  - Follow-up   │                      │                      │
│              └────────────────┘          ┌───────────▼────────────┐         │
│                                          │  Extractive Answerer   │         │
│                                          │  IDF-weighted sentence  │         │
│                                          │  scoring + abstention   │         │
│                                          └───────────┬────────────┘         │
│                                                      │                      │
│                                          ┌───────────▼────────────┐         │
│                                          │   Grade Adaptation     │         │
│                                          │   FK readability +     │         │
│                                          │   vocab simplification  │         │
│                                          └───────────┬────────────┘         │
│                                                      │                      │
│  ┌────────────────────────────────────────────────────▼──────────────────┐  │
│  │                     FastAPI Backend  (api.py)                         │  │
│  │  /ask  /mcq  /short_answer  /readability  /chapters  /health          │  │
│  └──────────────────────────────────────┬─────────────────────────────-─┘  │
│                                         │                                   │
│  ┌──────────────────────────────────────▼──────────────────────────────┐   │
│  │                   Streamlit UI  (app.py)                             │   │
│  │   Tutor Chat │ Practice Quiz (MCQ + SA) │ Analytics                  │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Module Inventory

| File | Role | Status |
|------|------|--------|
| `rag.py` | PDF loading, page chunker, Embedder (ST baseline), VectorStore, BM25, RRF, RAG class | ✅ |
| `textproc.py` | Tokenizer, stopwords, light stemmer, sentence splitter (from scratch) | ✅ |
| `lsa.py` | TF-IDF + LSA embedder (randomized SVD, from scratch) | ✅ |
| `extractive.py` | Extractive answerer with IDF-weighted coverage-based abstention | ✅ |
| `chunker.py` | **NEW** Section-aware chunker using font-size heading detection | ✅ |
| `reranker.py` | **NEW** From-scratch cross-encoder reranker (6 features, no BERT) | ✅ |
| `query_proc.py` | **NEW** Query classifier (rules + NB) + expander + follow-up handler | ✅ |
| `grade_adapt.py` | **NEW** Flesch-Kincaid readability + grade-appropriate vocab adaptation | ✅ |
| `mcq_gen.py` | **NEW** Cloze-deletion MCQ + short-answer generator, distractor selection | ✅ |
| `calibrate_oos.py` | **NEW** Precision-recall sweep to calibrate abstention threshold | ✅ |
| `metrics.py` | Hit@k, Recall@k, MRR, nDCG@k at page level | ✅ |
| `eval_retrieval.py` | Benchmark runner; compares indexes × modes × reranker × query-expand | ✅ |
| `benchmark.py` | Benchmark builder/reviewer/stats (rule + LLM backends) | ✅ |
| `qgen.py` | Rule-based question generator (7 syntactic patterns + 60 OOS) | ✅ |
| `api.py` | **NEW** FastAPI backend integrating all components | ✅ |
| `app.py` | **NEW** Streamlit UI (tutor chat, quiz, analytics) | ✅ |
| `tests.py` | **NEW** 47 unit tests + integration test class | ✅ |
| `main.py` | CLI entry point (build / ask / chat) | ✅ |

---

## 3. Data Flow

### 3.1 Index Build

```
data/class{6,7}/*.pdf
        │
        ▼ PyMuPDF page extraction
        │  + header/footer stripping (strip_running_lines)
        │  + ligature repair, glued-word split, sentence spacing fix
        ▼
 Pages (class, chapter, page, text)
        │
        ▼ Chunker: sentence-aware with overlap (page-level)
        │   OR section-aware across pages (chunker.py)
        ▼
 Chunks (id, class, chapter, page, text [, section_title, pages_spanned])
        │
        ├──▶ LSAEmbedder.fit_transform()  →  vectors.npy  (LSA index)
        │    TF-IDF (sublinear tf, smoothed idf, L2-norm)
        │    Randomized SVD (Halko 2011, from scratch), 150 dims
        │
        └──▶ Embedder.encode_docs()  →  vectors.npy  (ST index / baseline)
             BAAI/bge-small-en-v1.5, normalized
        │
        ▼
 index_{lsa,st,section}/ {chunks.json, vectors.npy, meta.json [, lsa_model.npz]}
```

### 3.2 Query Answering

```
User question
     │
     ▼ QueryProcessor.process()
     │   1. Follow-up resolution (history context injection)
     │   2. classify_query() → direct / why_how / comparison / multi_concept
     │   3. expand_query() → synonym substitution + reformulation
     │
     ▼ RAG.retrieve(best_expansion, mode=hybrid, k=5)
     │   dense: VectorStore.search(embedder.encode_query(q))
     │   bm25:  BM25.search(q)
     │   hybrid: rrf([dense, bm25])
     │
     ▼ Reranker.rerank(q, hits)
     │   6 features: coverage, proximity, density, section_match, semantic, position
     │
     ▼ ExtractiveAnswerer.answer(q, hits)
     │   coverage check → abstain if < calibrated threshold
     │   IDF-weighted sentence scoring (0.6·lexical + 0.4·semantic + 0.1·rank_bonus)
     │   near-duplicate removal, textbook ordering
     │
     ▼ format_adapted_answer(raw, grade)
     │   Flesch-Kincaid score → grade-appropriate vocabulary swaps
     │   long sentence splitting
     │
     ▼ Answer + sources + coverage score + question_type
```

---

## 4. Experiment Matrix (eval_retrieval.py)

| Experiment | Command | Purpose |
|---|---|---|
| Base comparison | `python eval_retrieval.py --indexes index_lsa index_st --modes dense bm25 hybrid` | LSA vs pretrained × 3 modes |
| Chunker comparison | `python eval_retrieval.py --indexes index_lsa index_section --modes hybrid` | Page vs section chunking |
| Reranker ablation | `python eval_retrieval.py --reranker` | Reranker delta |
| Query expansion | `python eval_retrieval.py --query-expand` | Expansion delta |
| Full pipeline | `python eval_retrieval.py --reranker --query-expand --indexes index_lsa index_st` | Best vs baseline |
| Grade filter | `python eval_retrieval.py --grade-filter` | Impact of grade scoping |

---

## 5. Benchmark Design

### 5.1 Generation

| Source | Count | Method |
|---|---|---|
| Rule-based (7 patterns) | ~350 | `qgen.py` + manual review |
| Hand-written application | ≥60 | `benchmark.py add` |
| Out-of-scope | 45–60 | OOS list + `benchmark.py generate-oos` |
| **Total verified** | **~450** | `benchmark.py review` |

### 5.2 Type Distribution (target)

| Type | Target % | Example |
|---|---|---|
| `direct` | 20% | "What is photosynthesis?" |
| `why_how` | 25% | "Why do metals conduct heat?" |
| `comparison` | 10% | "What is the difference between conductors and insulators?" |
| `application` | 20% | "Why does a steel spoon get hot in soup?" |
| `multi_concept` | 25% | "What is photosynthesis? Also, how do plants respire?" |
| `out_of_scope` | — | "Who won the IPL last year?" |

### 5.3 Caveat (reported in paper)

The rule-based generator's `max_df` specificity filter biases toward rare terms that BM25 excels at matching. Results from rule-generated questions and hand-written questions **must be reported separately** in the final evaluation table.

---

## 6. OOS Calibration

```
python calibrate_oos.py --index index_lsa --mode hybrid
```

- Sweeps threshold from min to max coverage score in 200 steps
- Maximises F1 on OOS precision/recall while keeping ≥85% of answerable questions un-declined
- Writes best threshold to `config.json` → picked up by `api.py`

---

## 7. Running the System

### 7.1 Setup

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python download_data.py          # downloads 24 chapter PDFs
```

### 7.2 Build Indexes

```bash
# From-scratch LSA index (primary)
python main.py build --embedder lsa --index index_lsa

# Pretrained baseline index
python main.py build --embedder st --index index_st

# Section-aware chunker index
python chunker.py --data data --index index_section --embedder lsa
```

### 7.3 Benchmark

```bash
python benchmark.py generate --llm rules --n 400
python benchmark.py generate-oos --llm rules
python benchmark.py add          # add ~60 hand-written application Qs
python benchmark.py review       # human review terminal UI
python benchmark.py stats
```

### 7.4 Calibrate & Evaluate

```bash
python calibrate_oos.py --index index_lsa --mode hybrid --plot
python eval_retrieval.py --indexes index_lsa index_st --modes dense bm25 hybrid
python eval_retrieval.py --indexes index_lsa index_section --modes hybrid
python eval_retrieval.py --reranker --query-expand
```

### 7.5 CLI Usage

```bash
python main.py ask "Why do plants need sunlight?" --cls 6 --index index_lsa --llm extractive
python main.py chat --cls 7 --index index_lsa --llm extractive
```

### 7.6 API + UI

```bash
uvicorn api:app --reload --port 8000   # terminal 1
streamlit run app.py                    # terminal 2
```

### 7.7 Tests

```bash
python -m pytest tests.py -v -k "not integration"   # 47 unit tests
python -m pytest tests.py -v                          # + integration (needs index)
```

---

## 8. Evaluation Metrics

All implemented from scratch in `metrics.py`:

| Metric | Formula | Purpose |
|---|---|---|
| Hit@k | 1 if any relevant page in top-k | Primary retrieval quality |
| Recall@k | \|found gold pages\| / \|all gold pages\| | Multi-concept coverage |
| MRR | 1 / rank of first relevant | Ranking quality |
| nDCG@k | DCG/iDCG using binary relevance | Position-weighted quality |

Relevance is judged at **page level**: a chunk is relevant iff its `(class, chapter, page)` matches any gold page. Duplicate pages in the retrieved list do not inflate scores.

---

## 9. Grounding & Honesty

The system is **extractive by design**: every answer sentence is a verbatim extract from the NCERT textbook, with an inline citation `[Class X | chYY | p.Z]`. This means:

- **Grounding is guaranteed by construction** (no hallucination possible from the answerer).
- The coverage score is an honest signal, not a confidence estimate from a model.
- When the system declines ("I could not find this in the textbook"), it is because the coverage score falls below the calibrated threshold, not because a classifier labelled the question as OOS.

This distinction is explicitly noted in the paper's evaluation section.

---

## 10. Known Limitations & Future Work

| Limitation | Impact | Mitigation |
|---|---|---|
| Page-level chunking cuts sentences at page boundaries | Some answers split across pages may be incomplete | Section-aware chunker (`chunker.py`) resolves this |
| Rule-based QGen biases toward BM25-friendly rare terms | Inflated BM25 scores on rule-generated Qs | Report rule-gen and hand-written Qs separately |
| OOS threshold is calibrated on the same benchmark used for eval | Risk of overfitting threshold | Use a held-out 20% of OOS items for calibration only |
| LSA vocabulary limited to textbook corpus | Poor generalisation to creative phrasings | Query expansion partially compensates |
| Sentence splitting at `[.!?]\s+` misses abbreviations | "Fig. 3" splits incorrectly | Regex handles most cases; tracked in `find_chars.py` |
