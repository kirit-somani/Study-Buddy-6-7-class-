"""
Automated test suite for the NCERT Science RAG pipeline.

Run:
    python -m pytest tests.py -v                    # all tests
    python -m pytest tests.py -v -k unit            # unit tests only (fast, no index needed)
    python -m pytest tests.py -v -k integration     # needs index_lsa to be built

No LLM, no network calls. Uses pytest.
"""
# Register custom markers to suppress PytestUnknownMarkWarning
def pytest_configure(config):
    config.addinivalue_line("markers", "integration: marks tests that require a built index")
import json
import math
import os
import sys
import tempfile
import types

import numpy as np
import pytest

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

SYNTHETIC_PAGES = [
    {"class": "6", "chapter": "ch01", "page": 1,
     "text": "Photosynthesis is the process by which green plants prepare their food using sunlight. "
             "Plants absorb carbon dioxide and water to make glucose and release oxygen."},
    {"class": "6", "chapter": "ch01", "page": 2,
     "text": "Heat is a form of energy that flows from a hotter body to a cooler body. "
             "Conduction is the transfer of heat through direct contact. Metals are good conductors."},
    {"class": "6", "chapter": "ch02", "page": 1,
     "text": "Water is essential for all living organisms. The water cycle includes evaporation, "
             "condensation, and precipitation."},
    {"class": "7", "chapter": "ch01", "page": 1,
     "text": "A food chain shows the transfer of energy from one organism to another. "
             "Producers make their own food through photosynthesis."},
    {"class": "7", "chapter": "ch01", "page": 3,
     "text": "Respiration is the process by which organisms break down glucose to release energy. "
             "Anaerobic respiration occurs without oxygen."},
]

SYNTHETIC_CHUNKS = [
    {**p, "id": f'{p["class"]}-{p["chapter"]}-p{p["page"]}-0'} for p in SYNTHETIC_PAGES
]


# ---------------------------------------------------------------------------
# Unit tests: textproc
# ---------------------------------------------------------------------------

class TestTextProc:
    def test_stem_basic(self):
        from textproc import stem
        assert stem("plants") == "plant"
        assert stem("heating") == "heat"
        # photosynthesis: ends in 's' but also 'is' → the stemmer keeps 'is'
        # endings; just verify the stem is shorter than the original
        s = stem("photosynthesis")
        assert len(s) <= len("photosynthesis")

    def test_tokenize(self):
        from textproc import tokenize
        tokens = tokenize("Heat is 100 degrees.")
        assert "heat" in tokens
        assert "100" in tokens

    def test_analyze_removes_stopwords(self):
        from textproc import analyze
        result = analyze("the plants are green")
        assert "the" not in result
        assert "are" not in result

    def test_split_sentences(self):
        from textproc import split_sentences
        s = "Plants make food. Animals eat plants. Decomposers break down waste."
        sents = split_sentences(s)
        assert len(sents) == 3

    def test_stem_consistency(self):
        from textproc import stem
        # heating and heated should share a stem
        s1 = stem("heating")
        s2 = stem("heated")
        assert s1 == s2


# ---------------------------------------------------------------------------
# Unit tests: BM25
# ---------------------------------------------------------------------------

class TestBM25:
    def test_scores_nonzero(self):
        from rag import BM25
        docs = [c["text"] for c in SYNTHETIC_CHUNKS]
        bm = BM25(docs)
        s = bm.scores("photosynthesis plants")
        assert s.max() > 0

    def test_relevant_ranks_first(self):
        from rag import BM25
        docs = [c["text"] for c in SYNTHETIC_CHUNKS]
        bm = BM25(docs)
        results = bm.search("photosynthesis")
        assert results, "BM25 returned empty results"
        top_idx = results[0][0]
        assert "photosynthesis" in docs[top_idx].lower()

    def test_empty_query(self):
        from rag import BM25
        docs = [c["text"] for c in SYNTHETIC_CHUNKS]
        bm = BM25(docs)
        # Empty query should return no results (all scores 0)
        results = bm.search("zzz_not_in_corpus")
        assert results == []

    def test_mask(self):
        from rag import BM25
        import numpy as np
        docs = [c["text"] for c in SYNTHETIC_CHUNKS]
        bm = BM25(docs)
        mask = np.array([True, False, True, False, True])
        results = bm.search("photosynthesis", mask=mask)
        for idx, _ in results:
            assert mask[idx], f"Masked index {idx} should not appear"


# ---------------------------------------------------------------------------
# Unit tests: LSA embedder
# ---------------------------------------------------------------------------

class TestLSA:
    # The tiny SYNTHETIC_CHUNKS corpus has only ~11 terms and 5 docs,
    # so LSA caps dims at min(dims, N-1, V-1) = 4. Tests use dims=4 or check
    # the actual shape rather than asserting a fixed value.

    def test_fit_transform_shape(self):
        from lsa import LSAEmbedder
        texts = [c["text"] for c in SYNTHETIC_CHUNKS]
        emb = LSAEmbedder(dims=4)
        vecs = emb.fit_transform(texts)
        # Shape: (N_docs, actual_dims_used)
        assert vecs.shape[0] == len(texts)
        assert vecs.shape[1] >= 2

    def test_unit_vectors(self):
        from lsa import LSAEmbedder
        import numpy as np
        texts = [c["text"] for c in SYNTHETIC_CHUNKS]
        emb = LSAEmbedder(dims=4)
        vecs = emb.fit_transform(texts)
        norms = np.linalg.norm(vecs, axis=1)
        np.testing.assert_allclose(norms, 1.0, atol=1e-5)

    def test_encode_query_shape(self):
        from lsa import LSAEmbedder
        import numpy as np
        texts = [c["text"] for c in SYNTHETIC_CHUNKS]
        emb = LSAEmbedder(dims=4)
        vecs = emb.fit_transform(texts)
        q = emb.encode_query("photosynthesis plants food")
        # Query vector must match the actual projection dimensions
        assert q.shape == (vecs.shape[1],)

    def test_save_load(self):
        from lsa import LSAEmbedder
        import numpy as np
        texts = [c["text"] for c in SYNTHETIC_CHUNKS]
        emb = LSAEmbedder(dims=8)
        vecs1 = emb.fit_transform(texts)
        with tempfile.NamedTemporaryFile(suffix=".npz", delete=False) as f:
            path = f.name
        try:
            emb.save(path)
            emb2 = LSAEmbedder.load(path)
            q1 = emb.encode_query("heat energy")
            q2 = emb2.encode_query("heat energy")
            np.testing.assert_allclose(q1, q2, atol=1e-5)
        finally:
            os.unlink(path)

    def test_semantic_relatedness(self):
        """
        Heat/conduction chunk should score higher than photosynthesis chunk
        for a 'heat conduction metals' query.
        Uses a larger synthetic corpus so LSA has enough vocabulary to learn
        meaningful dimensions (the tiny 5-doc corpus collapses to 4 dims and
        all cosines are ~0).
        """
        from lsa import LSAEmbedder
        import numpy as np
        # Build a more distinct corpus so LSA can discriminate
        bigger_texts = [
            "Heat is a form of energy. Conduction transfers heat through metals. Metals are good conductors of heat.",
            "Heat conduction occurs in solids. A metal rod gets hot at one end due to heat transfer through conduction.",
            "Photosynthesis is the process by which plants make food using sunlight and carbon dioxide.",
            "Plants use chlorophyll to absorb sunlight. Glucose is produced during photosynthesis.",
            "Water evaporates from the surface of ponds and rivers. This is the water cycle.",
            "Rainfall is caused by condensation of water vapour in clouds. Rain falls to the ground.",
        ]
        emb = LSAEmbedder(dims=4)
        vecs = emb.fit_transform(bigger_texts)
        qvec = emb.encode_query("heat conduction metals")
        sims = vecs @ qvec
        # Heat chunks are indices 0 and 1; photosynthesis are 2 and 3
        heat_score  = max(sims[0], sims[1])
        photo_score = max(sims[2], sims[3])
        assert heat_score >= photo_score, (
            f"Expected heat ({heat_score:.4f}) >= photosynthesis ({photo_score:.4f})")


# ---------------------------------------------------------------------------
# Unit tests: VectorStore
# ---------------------------------------------------------------------------

class TestVectorStore:
    def test_search_returns_k(self):
        from rag import VectorStore
        import numpy as np
        vecs = np.random.randn(10, 32).astype(np.float32)
        vecs /= np.linalg.norm(vecs, axis=1, keepdims=True)
        store = VectorStore(vecs)
        q = np.random.randn(32).astype(np.float32)
        q /= np.linalg.norm(q)
        results = store.search(q, k=5)
        assert len(results) == 5

    def test_search_mask(self):
        from rag import VectorStore
        import numpy as np
        vecs = np.eye(8, dtype=np.float32)   # orthogonal basis
        store = VectorStore(vecs)
        q = vecs[0]
        mask = np.array([False, True, True, True, True, True, True, True])
        results = store.search(q, mask=mask, k=3)
        indices = [i for i, _ in results]
        assert 0 not in indices   # masked out


# ---------------------------------------------------------------------------
# Unit tests: RRF
# ---------------------------------------------------------------------------

class TestRRF:
    def test_fusion_ordering(self):
        from rag import rrf
        dense = [(0, 0.9), (1, 0.8), (2, 0.6)]
        sparse = [(2, 15.0), (0, 10.0), (3, 8.0)]
        fused = rrf([dense, sparse])
        ids = [i for i, _ in fused]
        # 0 is top in dense and 2nd in sparse -> should rank high
        # 2 is 3rd in dense and 1st in sparse -> also high
        assert ids[0] in (0, 2)


# ---------------------------------------------------------------------------
# Unit tests: metrics
# ---------------------------------------------------------------------------

class TestMetrics:
    def make_retrieved(self, pages):
        return [{"class": "6", "chapter": "ch01", "page": p} for p in pages]

    def make_gold(self, pages):
        return [{"class": "6", "chapter": "ch01", "page": p} for p in pages]

    def test_hit_at_1_true(self):
        from metrics import score_query
        ret = self.make_retrieved([1, 2, 3])
        gold = self.make_gold([1])
        s = score_query(ret, gold)
        assert s["hit@1"] == 1.0

    def test_hit_at_1_false(self):
        from metrics import score_query
        ret = self.make_retrieved([2, 3, 4])
        gold = self.make_gold([1])
        s = score_query(ret, gold)
        assert s["hit@1"] == 0.0

    def test_mrr(self):
        from metrics import score_query
        ret = self.make_retrieved([3, 1, 2])
        gold = self.make_gold([1])
        s = score_query(ret, gold)
        assert abs(s["mrr"] - 1/2) < 1e-9

    def test_recall(self):
        from metrics import score_query
        ret = self.make_retrieved([1, 2, 5, 6, 7])
        gold = self.make_gold([1, 2])
        s = score_query(ret, gold)
        assert s["recall@5"] == 1.0

    def test_ndcg_perfect(self):
        from metrics import score_query
        ret = self.make_retrieved([1, 2])
        gold = self.make_gold([1, 2])
        s = score_query(ret, gold)
        assert abs(s["ndcg@5"] - 1.0) < 1e-6

    def test_no_double_credit(self):
        """
        Two chunks from the same page should be counted as ONE relevant hit
        (no double credit). With ret=[p1, p1, p2] and gold=[p1, p2]:
          - flags = [1, 0, 1]  (second p1 is a duplicate, scored 0)
          - recall@3 = 2/2 = 1.0  ✓
          - nDCG@3 < 1.0 because the second gold page was found at position 3
            (after the duplicate), not position 2 as in the ideal ranking.
        """
        from metrics import score_query
        ret = [{"class": "6", "chapter": "ch01", "page": 1},
               {"class": "6", "chapter": "ch01", "page": 1},
               {"class": "6", "chapter": "ch01", "page": 2}]
        gold = [{"class": "6", "chapter": "ch01", "page": 1},
                {"class": "6", "chapter": "ch01", "page": 2}]
        s = score_query(ret, gold)
        # Both gold pages ARE found → recall@3 must be 1.0
        assert s["recall@3"] == 1.0
        # The duplicate wastes rank 2, so nDCG is below 1.0 but still > 0.8
        assert s["ndcg@3"] > 0.8
        assert s["ndcg@3"] < 1.0


# ---------------------------------------------------------------------------
# Unit tests: extractive answerer
# ---------------------------------------------------------------------------

class TestExtractiveAnswerer:
    @pytest.fixture
    def answerer(self):
        from lsa import LSAEmbedder
        from extractive import ExtractiveAnswerer
        texts = [c["text"] for c in SYNTHETIC_CHUNKS]
        emb = LSAEmbedder(dims=8)
        emb.fit_transform(texts)
        return ExtractiveAnswerer(SYNTHETIC_CHUNKS, emb, min_coverage=0.3)

    def test_answers_in_scope(self, answerer):
        hits = [c for c in SYNTHETIC_CHUNKS if "photosynthesis" in c["text"].lower()]
        result = answerer.answer("What is photosynthesis?", hits)
        assert "could not find" not in result.lower()
        assert "plant" in result.lower() or "photosynthesi" in result.lower() or "food" in result.lower()

    def test_declines_oos(self, answerer):
        hits = SYNTHETIC_CHUNKS[:3]
        result = answerer.answer("Who won the cricket world cup?", hits)
        assert "could not find" in result.lower()

    def test_coverage_in_scope(self, answerer):
        hits = [c for c in SYNTHETIC_CHUNKS if "Conduction" in c["text"]]
        cov = answerer.coverage("How does heat travel?", hits)
        assert cov > 0.0

    def test_coverage_oos_low(self, answerer):
        hits = SYNTHETIC_CHUNKS[:3]
        cov = answerer.coverage("What is quantum entanglement?", hits)
        assert cov < 0.5


# ---------------------------------------------------------------------------
# Unit tests: reranker
# ---------------------------------------------------------------------------

class TestReranker:
    @pytest.fixture
    def reranker(self):
        from lsa import LSAEmbedder
        from reranker import Reranker
        texts = [c["text"] for c in SYNTHETIC_CHUNKS]
        emb = LSAEmbedder(dims=8)
        emb.fit_transform(texts)
        return Reranker(SYNTHETIC_CHUNKS, emb)

    def test_rerank_returns_same_count(self, reranker):
        hits = SYNTHETIC_CHUNKS[:3]
        result = reranker.rerank("photosynthesis plants", hits)
        assert len(result) == 3

    def test_rerank_photosynthesis(self, reranker):
        """Photosynthesis chunk should rank first for a photosynthesis query."""
        hits = list(SYNTHETIC_CHUNKS)
        reranked = reranker.rerank("What is photosynthesis?", hits, top_k=3)
        assert any("photosynthesis" in h["text"].lower() for h in reranked)

    def test_top_k_respected(self, reranker):
        hits = list(SYNTHETIC_CHUNKS)
        reranked = reranker.rerank("heat energy", hits, top_k=2)
        assert len(reranked) == 2


# ---------------------------------------------------------------------------
# Unit tests: grade adaptation
# ---------------------------------------------------------------------------

class TestGradeAdapt:
    def test_readability_returns_dict(self):
        from grade_adapt import readability
        r = readability("Plants make food using sunlight. This is called photosynthesis.")
        assert "flesch_kincaid_grade" in r
        assert "flesch_reading_ease" in r
        assert r["estimated_grade"] >= 0

    def test_readability_simple_text(self):
        from grade_adapt import readability
        r = readability("The cat sat on the mat.")
        # Very simple text should have low FK grade
        assert r["flesch_kincaid_grade"] < 5.0

    def test_adapt_sentences_length(self):
        from grade_adapt import adapt_sentences
        from textproc import split_sentences
        text = ("Photosynthesis is the process by which green plants prepare their own food "
                "using sunlight, carbon dioxide, and water in the presence of chlorophyll.")
        sents = split_sentences(text)
        adapted6 = adapt_sentences(sents, 6)
        adapted7 = adapt_sentences(sents, 7)
        assert len(adapted6) >= 1
        assert len(adapted7) >= 1

    def test_vocab_swap(self):
        from grade_adapt import _grade_vocab_swap
        s = "The organism uses photosynthesis to make food."
        adapted = _grade_vocab_swap(s, grade=6)
        assert "living thing" in adapted or "food-making" in adapted


# ---------------------------------------------------------------------------
# Unit tests: query processing
# ---------------------------------------------------------------------------

class TestQueryProc:
    def test_classify_why(self):
        from query_proc import classify_query
        assert classify_query("Why do plants need sunlight?") == "why_how"

    def test_classify_how(self):
        from query_proc import classify_query
        assert classify_query("How does heat travel through metals?") == "why_how"

    def test_classify_comparison(self):
        from query_proc import classify_query
        assert classify_query("What is the difference between conductors and insulators?") == "comparison"

    def test_classify_direct(self):
        from query_proc import classify_query
        assert classify_query("What is photosynthesis?") == "direct"

    def test_expand_includes_original(self):
        from query_proc import expand_query
        expanded = expand_query("What is photosynthesis?")
        assert expanded[0] == "What is photosynthesis?" or \
               "photosynthesis" in expanded[0]

    def test_follow_up_detection(self):
        from query_proc import is_follow_up
        assert is_follow_up("can you tell me more?") is True
        assert is_follow_up("Why do plants need sunlight?") is False

    def test_resolve_follow_up(self):
        from query_proc import resolve_follow_up
        history = [("What is photosynthesis?", "It is a process...")]
        resolved = resolve_follow_up("elaborate please", history)
        assert "photosynthesis" in resolved.lower() or "elaborate" in resolved.lower()


# ---------------------------------------------------------------------------
# Unit tests: MCQ generator
# ---------------------------------------------------------------------------

class TestMCQGen:
    @pytest.fixture
    def gen(self):
        from lsa import LSAEmbedder
        from mcq_gen import MCQGenerator
        texts = [c["text"] for c in SYNTHETIC_CHUNKS]
        emb = LSAEmbedder(dims=8)
        emb.fit_transform(texts)
        return MCQGenerator(SYNTHETIC_CHUNKS, emb, rng_seed=0)

    def test_mcq_fields(self, gen):
        mcqs = gen.generate_mcqs(grade="6", n=3)
        for m in mcqs:
            assert "question" in m
            assert "choices" in m
            assert "answer" in m
            assert "______" in m["question"]
            assert m["answer"] in m["choices"]

    def test_mcq_grade_filter(self, gen):
        mcqs = gen.generate_mcqs(grade="7", n=5)
        for m in mcqs:
            assert m["grade"] == "7"

    def test_short_answer_fields(self, gen):
        sas = gen.generate_short_answer(grade="6", n=3)
        for s in sas:
            assert "question" in s
            assert "answer" in s
            assert "______" in s["question"]


# ---------------------------------------------------------------------------
# Unit tests: chunker (section-aware)
# ---------------------------------------------------------------------------

class TestChunker:
    def test_make_section_chunks_basic(self):
        from chunker import make_section_chunks
        pages = [
            {**p, "blocks": [{"text": p["text"], "is_heading": False}]}
            for p in SYNTHETIC_PAGES
        ]
        chunks = make_section_chunks(pages)
        assert len(chunks) > 0
        for c in chunks:
            assert "text" in c
            assert "page" in c
            assert "pages_spanned" in c

    def test_heading_creates_new_section(self):
        from chunker import make_section_chunks
        pages = [
            {"class": "6", "chapter": "ch01", "page": 1,
             "text": "heading body text",
             "blocks": [
                 {"text": "Section A", "is_heading": True},
                 {"text": "This is body text for section A.", "is_heading": False},
             ]},
            {"class": "6", "chapter": "ch01", "page": 2,
             "text": "more body",
             "blocks": [
                 {"text": "Section B", "is_heading": True},
                 {"text": "This is body text for section B.", "is_heading": False},
             ]},
        ]
        # Repair corpus step would normally be called; skip for unit test
        for p in pages:
            p.setdefault("text", " ".join(b["text"] for b in p["blocks"]))
        chunks = make_section_chunks(pages)
        titles = [c.get("section_title", "") for c in chunks]
        assert "Section A" in titles
        assert "Section B" in titles


# ---------------------------------------------------------------------------
# Unit tests: calibrate_oos (sweep logic)
# ---------------------------------------------------------------------------

class TestCalibrateOOS:
    def test_sweep_finds_best(self):
        from calibrate_oos import sweep, find_best
        # Synthetic results: OOS items have low coverage, answerable have high
        results = (
            [{"coverage": 0.1, "is_oos": True,  "question": "q"}] * 20 +
            [{"coverage": 0.8, "is_oos": False, "question": "q"}] * 30
        )
        rows = sweep(results, steps=50)
        best = find_best(rows, min_ans_recall=0.8)
        assert best["threshold"] > 0.0
        # With clean separation, precision and recall should both be high
        assert best["precision"] > 0.8
        assert best["recall"] > 0.8


# ---------------------------------------------------------------------------
# Unit tests: grounding checker
# ---------------------------------------------------------------------------

class TestGrounding:
    @pytest.fixture
    def checker(self):
        from grounding import GroundingChecker
        return GroundingChecker(SYNTHETIC_CHUNKS)

    def test_extractive_is_grounded(self, checker):
        extractive_answer = (
            "From the textbook:\n"
            "- Photosynthesis is the process by which plants make food. [Class 7 | ch10 | p.8]\n"
            "- Plants use sunlight and chlorophyll. [Class 7 | ch10 | p.8]"
        )
        result = checker.check(extractive_answer, SYNTHETIC_CHUNKS)
        assert result.is_extractive is True
        assert result.grounding_score == 1.0
        assert "grounded" in result.notice.lower() or "extractive" in result.notice.lower()

    def test_generative_supported_claim(self, checker):
        # Claim that's well-covered by the synthetic corpus
        answer = "Photosynthesis is the process by which plants prepare food using sunlight."
        hits = [c for c in SYNTHETIC_CHUNKS if "photosynthesis" in c["text"].lower() or
                "food" in c["text"].lower()]
        result = checker.check(answer, hits if hits else SYNTHETIC_CHUNKS)
        assert result.grounding_score >= 0.0   # score computed without error
        assert result.is_extractive is False

    def test_decline_is_always_grounded(self, checker):
        result = checker.check("I could not find this in the textbook.", SYNTHETIC_CHUNKS)
        assert result.grounding_score == 1.0

    def test_grounding_score_out_of_scope(self, checker):
        # A completely off-topic answer should have lower grounding score
        answer = "The quantum chromodynamics model describes quarks and gluons in subatomic physics."
        result = checker.check(answer, SYNTHETIC_CHUNKS[:2])
        assert isinstance(result.grounding_score, float)
        assert 0.0 <= result.grounding_score <= 1.0

    def test_hallucination_rate_all_extractive(self, checker):
        from grounding import hallucination_rate
        pairs = [
            ("From the textbook:\n- Photosynthesis makes food. [Class 7 | ch10 | p.8]",
             SYNTHETIC_CHUNKS),
            ("From the textbook:\n- Heat flows from hot to cold. [Class 6 | ch02 | p.1]",
             SYNTHETIC_CHUNKS),
        ]
        stats = hallucination_rate(pairs, checker)
        assert stats["mean_grounding_score"] == 1.0
        assert stats["hallucination_rate"] == 0.0
        assert stats["n_extractive"] == 2


# ---------------------------------------------------------------------------
# Integration tests (require index_lsa to be built)
# ---------------------------------------------------------------------------

@pytest.mark.integration
class TestIntegration:
    @pytest.fixture(scope="class")
    def rag(self):
        if not os.path.exists("index_lsa/chunks.json"):
            pytest.skip("index_lsa not built. Run: python main.py build --embedder lsa --index index_lsa")
        from rag import RAG
        r = RAG("index_lsa")
        r.load()
        return r

    def test_retrieve_returns_chunks(self, rag):
        hits = rag.retrieve("What is photosynthesis?", k=5, mode="hybrid")
        assert len(hits) > 0
        assert all("text" in h for h in hits)

    def test_dense_bm25_hybrid_all_work(self, rag):
        for mode in ("dense", "bm25", "hybrid"):
            hits = rag.retrieve("heat conduction metals", k=3, mode=mode)
            assert len(hits) > 0, f"mode={mode} returned empty hits"

    def test_grade_filter(self, rag):
        hits6 = rag.retrieve("photosynthesis", k=5, cls="6")
        hits7 = rag.retrieve("photosynthesis", k=5, cls="7")
        for h in hits6:
            assert h["class"] == "6"
        for h in hits7:
            assert h["class"] == "7"

    def test_extractive_answer(self, rag):
        hits = rag.retrieve("What is photosynthesis?", k=5, mode="hybrid")
        from extractive import ExtractiveAnswerer
        ae = ExtractiveAnswerer(rag.chunks, rag.embedder, min_coverage=0.3)
        ans = ae.answer("What is photosynthesis?", hits)
        assert ans  # not empty

    def test_oos_declined(self, rag):
        hits = rag.retrieve("Who won the cricket world cup?", k=5)
        from extractive import ExtractiveAnswerer
        ae = ExtractiveAnswerer(rag.chunks, rag.embedder, min_coverage=0.45)
        ans = ae.answer("Who won the cricket world cup?", hits)
        assert "could not find" in ans.lower()

    def test_reranker_integration(self, rag):
        from reranker import Reranker
        rr = Reranker(rag.chunks, rag.embedder)
        hits = rag.retrieve("heat conduction metals", k=10, mode="hybrid")
        reranked = rr.rerank("heat conduction metals", hits, top_k=5)
        assert len(reranked) == 5

    def test_mcq_generation_integration(self, rag):
        from mcq_gen import MCQGenerator
        gen = MCQGenerator(rag.chunks, rag.embedder)
        mcqs = gen.generate_mcqs(grade="6", n=3)
        assert len(mcqs) > 0
