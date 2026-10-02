"""
From-scratch cross-encoder reranker.

Design:
  - No BERT, no LLM. Uses lexical + lightweight semantic signals only.
  - Computes a richer relevance score for (query, chunk) pairs than BM25/cosine alone.
  - Plugs into RAG.retrieve() as a post-retrieval re-ranking step.

Scoring features (all from scratch, interpretable):
  1. IDF-weighted term coverage  (fraction of query terms found in chunk)
  2. Term proximity bonus        (rare query terms appear near each other in the chunk)
  3. Title/section-start bonus   (chunk starts with section title matching query)
  4. Density bonus               (answer terms concentrated in a short window)
  5. Semantic cosine             (reuses the existing LSA/ST vector, already computed in retrieval)
  6. Position bonus              (earlier chunks are slightly favoured as textbooks flow logically)

Weights are set conservatively so no single feature dominates.
The reranker is trained/calibrated using the benchmark (calibrate_reranker.py, not needed for the core system).

Usage:
    from reranker import Reranker
    rr = Reranker(chunks, embedder)          # one-time initialisation
    hits = rr.rerank(query, hits, top_k=5)  # returns re-ordered hits
"""
import math
import re
from collections import Counter

import numpy as np

from textproc import analyze, split_sentences


class Reranker:
    """
    Rerank a list of retrieved chunks for a query.

    Parameters
    ----------
    chunks  : list of chunk dicts (same schema as RAG.chunks)
    embedder: the index's Embedder or LSAEmbedder (used for semantic cosine)
    weights : dict overriding default feature weights
    """

    _DEFAULT_WEIGHTS = {
        "coverage":  0.35,   # IDF-weighted term coverage
        "proximity": 0.15,   # term proximity in chunk
        "density":   0.10,   # answer term density
        "section":   0.10,   # section-title match
        "semantic":  0.25,   # embedding cosine (already fast: hit.vec is precomputed)
        "position":  0.05,   # position in corpus (slight prior that earlier = more basic)
    }

    def __init__(self, chunks, embedder=None, weights=None):
        self.embedder = embedder
        self.weights = {**self._DEFAULT_WEIGHTS, **(weights or {})}

        # Build corpus IDF for coverage scoring
        df = Counter()
        for c in chunks:
            df.update(set(analyze(c["text"])))
        N = len(chunks)
        self.idf = {t: math.log((N + 1) / (v + 1)) + 1.0 for t, v in df.items()}
        self.unseen_idf = math.log(N + 1) + 1.0
        self._n_chunks = N

    def _idf(self, t):
        return self.idf.get(t, self.unseen_idf)

    # ------------------------------------------------------------------
    # Individual feature scorers
    # ------------------------------------------------------------------

    def _coverage(self, q_terms, chunk_terms):
        """IDF-weighted fraction of query terms found in chunk."""
        if not q_terms:
            return 0.0
        q_mass = sum(self._idf(t) for t in q_terms) or 1.0
        found  = sum(self._idf(t) for t in q_terms if t in chunk_terms)
        return found / q_mass

    def _proximity(self, q_terms, text):
        """
        Bonus when rare query terms appear close together in the chunk.
        Score = 1 / (1 + min_span_length / 10) where min_span_length is the
        shortest window of words that contains all matching query terms.
        """
        tokens = re.findall(r"[a-z0-9]+", text.lower())
        positions = {}
        for i, tok in enumerate(tokens):
            if tok in q_terms:
                positions.setdefault(tok, []).append(i)
        found_terms = [t for t in q_terms if t in positions]
        if len(found_terms) < 2:
            return 0.0
        # Sliding window: for each combination of one position per term, find min span
        min_span = len(tokens)
        # Simple greedy: sort all term occurrences, slide a window
        events = sorted((pos, t) for t, poses in positions.items() for pos in poses)
        ptr = Counter()
        left = 0
        for right, term in events:
            ptr[term] += 1
            while all(ptr[t] > 0 for t in found_terms):
                min_span = min(min_span, right - events[left][0])
                ptr[events[left][1]] -= 1
                left += 1
        return 1.0 / (1.0 + min_span / 10.0)

    def _density(self, q_terms, text, window=50):
        """
        Score = max fraction of words in any window of `window` words that are query terms.
        Rewards passages where relevant content is concentrated.
        """
        tokens = re.findall(r"[a-z0-9]+", text.lower())
        if not tokens or not q_terms:
            return 0.0
        hits = [1 if t in q_terms else 0 for t in tokens]
        best = 0
        w = min(window, len(hits))
        cur = sum(hits[:w])
        best = cur
        for i in range(w, len(hits)):
            cur += hits[i] - hits[i - w]
            best = max(best, cur)
        return best / w

    def _section_title_match(self, q_terms, chunk):
        """Bonus if the chunk's section_title contains query terms."""
        title = chunk.get("section_title", "")
        if not title:
            return 0.0
        title_terms = set(analyze(title))
        if not title_terms or not q_terms:
            return 0.0
        return len(q_terms & title_terms) / max(1, len(q_terms))

    def _position(self, chunk_page, chunk_chapter, chunk_class):
        """
        Slight prior: earlier chapters/pages are likelier to have foundational answers.
        Normalized to [0, 1]; not a strong signal.
        """
        # Use page number as a proxy: normalize by 400 (approx total pages).
        try:
            return max(0.0, 1.0 - int(chunk_page) / 400.0)
        except (ValueError, TypeError):
            return 0.5

    # ------------------------------------------------------------------
    # Main reranking method
    # ------------------------------------------------------------------

    def score(self, query, chunk, qvec=None):
        """Compute a scalar reranking score for (query, chunk)."""
        q_terms = set(analyze(query))
        chunk_terms = set(analyze(chunk["text"]))

        f_cov  = self._coverage(q_terms, chunk_terms)
        f_prox = self._proximity(q_terms, chunk["text"])
        f_dens = self._density(q_terms, chunk["text"])
        f_sec  = self._section_title_match(q_terms, chunk)
        f_pos  = self._position(chunk.get("page", 0), chunk.get("chapter"), chunk.get("class"))

        # Semantic cosine via embedder (encode the chunk on-the-fly is expensive;
        # the caller can pass precomputed qvec and we encode the chunk text once).
        f_sem = 0.0
        if self.embedder is not None and qvec is not None:
            cvec = self.embedder.encode_docs([chunk["text"]])[0]
            f_sem = float(np.dot(qvec, cvec))
            f_sem = max(0.0, f_sem)   # cosine can be negative for LSA

        w = self.weights
        score = (w["coverage"]  * f_cov +
                 w["proximity"] * f_prox +
                 w["density"]   * f_dens +
                 w["section"]   * f_sec +
                 w["semantic"]  * f_sem +
                 w["position"]  * f_pos)
        return score, {
            "coverage": round(f_cov, 4),
            "proximity": round(f_prox, 4),
            "density": round(f_dens, 4),
            "section": round(f_sec, 4),
            "semantic": round(f_sem, 4),
            "position": round(f_pos, 4),
        }

    def rerank(self, query, hits, top_k=None, verbose=False):
        """
        Re-rank `hits` (list of chunk dicts from RAG.retrieve) and return
        the top_k best chunks.
        """
        if not hits:
            return hits

        qvec = None
        if self.embedder is not None:
            qvec = self.embedder.encode_query(query)

        scored = []
        for h in hits:
            sc, feats = self.score(query, h, qvec)
            scored.append((sc, feats, h))

        scored.sort(key=lambda x: -x[0])
        if verbose:
            print(f"\nReranker scores for: '{query}'")
            for sc, feats, h in scored:
                print(f"  {sc:.4f}  [Class {h['class']} | {h['chapter']} | p.{h['page']}]  {feats}")

        result = [h for _, _, h in scored]
        return result[:top_k] if top_k else result
