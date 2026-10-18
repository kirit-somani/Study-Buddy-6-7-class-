# NCERT RAG — Project Status & Playbook

## What was just built (this session)

| File | What it does |
|------|--------------|
| [`calibrate_oos.py`](file:///Users/kiritsomani/Desktop/ncert_rag/calibrate_oos.py) | PR-curve sweep to calibrate the abstention threshold from benchmark data; saves result to `config.json` |
| [`chunker.py`](file:///Users/kiritsomani/Desktop/ncert_rag/chunker.py) | Section-aware chunker using PyMuPDF font-size heading detection; chunks flow across page boundaries; drop-in comparison target for `eval_retrieval.py` |
| [`reranker.py`](file:///Users/kiritsomani/Desktop/ncert_rag/reranker.py) | From-scratch cross-encoder reranker with 6 interpretable features (coverage, proximity, density, section-title match, semantic cosine, position) |
| [`query_proc.py`](file:///Users/kiritsomani/Desktop/ncert_rag/query_proc.py) | Query classifier (rule-based + optional NB trained from benchmark), synonym-based expander, follow-up resolution |
| [`grade_adapt.py`](file:///Users/kiritsomani/Desktop/ncert_rag/grade_adapt.py) | Flesch-Kincaid readability scoring from scratch + grade-appropriate vocabulary swaps + sentence splitting |
| [`mcq_gen.py`](file:///Users/kiritsomani/Desktop/ncert_rag/mcq_gen.py) | Cloze-deletion MCQ + short-answer generator with distractor selection from same-chapter vocabulary |
| [`api.py`](file:///Users/kiritsomani/Desktop/ncert_rag/api.py) | FastAPI backend: `/ask`, `/mcq`, `/short_answer`, `/readability`, `/chapters`, `/health`, `/session/reset` |
| [`app.py`](file:///Users/kiritsomani/Desktop/ncert_rag/app.py) | Streamlit UI: Tutor Chat, Practice Quiz, Analytics modes |
| [`tests.py`](file:///Users/kiritsomani/Desktop/ncert_rag/tests.py) | 47 unit tests (all pass) + integration test class |
| [`eval_retrieval.py`](file:///Users/kiritsomani/Desktop/ncert_rag/eval_retrieval.py) | Extended with `--reranker`, `--query-expand`, `--types`, multiple indexes |
| [`requirements.txt`](file:///Users/kiritsomani/Desktop/ncert_rag/requirements.txt) | Added fastapi, uvicorn, streamlit, pytest |
| [`ARCHITECTURE.md`](file:///Users/kiritsomani/Desktop/ncert_rag/ARCHITECTURE.md) | Full architecture doc, module inventory, data-flow, experiment matrix, evaluation notes |

**Unit test result: 47/47 passed ✅**

---

## Remaining work (ordered)

### Step 1 — Generate & review the benchmark (immediate, manual work needed)

```bash
# Generate rule-based questions (~400)
python benchmark.py generate --llm rules --n 400

# Generate OOS questions (45)
python benchmark.py generate-oos --llm rules

# Review in terminal (accept / edit / reject)
python benchmark.py review

# Add ~60 hand-written application questions
python benchmark.py add

# Check counts
python benchmark.py stats
```

> **Caveat to document**: rule-gen questions use a `max_df` specificity filter that biases results toward BM25. Keep rule-gen and hand-written results in **separate columns** of the evaluation table.

### Step 2 — First retrieval comparison (after benchmark has ≥100 verified items)

```bash
# LSA vs pretrained, all 3 modes
python eval_retrieval.py \
  --indexes index_lsa index_st \
  --modes dense bm25 hybrid \
  --include-unverified    # remove once ≥100 verified

# Section chunker vs page chunker
python chunker.py --data data --index index_section --embedder lsa
python eval_retrieval.py \
  --indexes index_lsa index_section \
  --modes hybrid
```

### Step 3 — Calibrate OOS threshold (after benchmark has OOS items)

```bash
python calibrate_oos.py --index index_lsa --mode hybrid --plot
# Writes best threshold to config.json
```

### Step 4 — Full pipeline eval (with reranker + query expansion)

```bash
python eval_retrieval.py \
  --indexes index_lsa index_st \
  --modes hybrid \
  --reranker \
  --query-expand

# Train NB query classifier from benchmark (auto-triggered by QueryProcessor)
# once benchmark has ≥20 verified items per type
```

### Step 5 — Install new dependencies & smoke-test the API

```bash
pip install -r requirements.txt
uvicorn api:app --reload --port 8000
# In a second terminal:
curl http://localhost:8000/health
curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"question":"What is photosynthesis?","grade":"6"}'
streamlit run app.py
```

### Step 6 — Run integration tests

```bash
python -m pytest tests.py -v   # includes integration tests once index_lsa is loaded
```

---

## Key design decisions to document in the paper

| Decision | Rationale |
|----------|-----------|
| LSA (TF-IDF + randomized SVD) as primary embedder | No neural net; interpretable; demonstrates from-scratch implementation |
| BGE-small as **baseline only** | Required by constraint; used solely for comparison |
| RRF for hybrid fusion | Parameter-free; robust to score-scale differences between dense and BM25 |
| Coverage-based abstention | Honest: no black-box classifier; explains what the system can and cannot answer |
| Extractive answerer | Grounded by construction; no hallucination; every sentence is a textbook quote with citation |
| Page-level relevance in metrics | Avoids inflation from multiple chunks on the same page |
| Separate reporting for rule-gen vs hand-written questions | Rule-gen filter biases BM25; honest methodology requires separate tables |

---

## File tree after this session

```
ncert_rag/
├── rag.py                  (PDF load, page chunker, BM25, VectorStore, RRF, RAG)
├── textproc.py             (tokenizer, stemmer, stopwords)
├── lsa.py                  (TF-IDF + LSA, randomized SVD)
├── extractive.py           (extractive answerer, abstention)
├── chunker.py              ← NEW section-aware chunker
├── reranker.py             ← NEW from-scratch reranker
├── query_proc.py           ← NEW query classifier + expander + follow-up
├── grade_adapt.py          ← NEW FK readability + grade adaptation
├── mcq_gen.py              ← NEW MCQ + short-answer generator
├── calibrate_oos.py        ← NEW OOS threshold calibration
├── metrics.py              (Hit@k, Recall@k, MRR, nDCG@k)
├── eval_retrieval.py       (extended: reranker, query-expand, multi-index)
├── benchmark.py            (benchmark builder/reviewer/stats)
├── qgen.py                 (rule-based question generator)
├── main.py                 (CLI: build / ask / chat)
├── api.py                  ← NEW FastAPI backend
├── app.py                  ← NEW Streamlit UI
├── tests.py                ← NEW 47 unit + integration tests
├── ARCHITECTURE.md         ← NEW full design document
├── requirements.txt        (updated with fastapi, uvicorn, streamlit, pytest)
├── config.json             (written by calibrate_oos.py; read by api.py)
└── results/
    ├── retrieval_results.csv
    └── oos_calibration.csv
```
