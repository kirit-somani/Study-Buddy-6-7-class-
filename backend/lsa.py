"""
From-scratch embeddings: TF-IDF + Latent Semantic Analysis (LSA).

Pipeline:
  1. Vocabulary + document frequencies (terms from textproc.analyze: stemmed, no stopwords)
  2. TF-IDF matrix X (N chunks x V terms): sublinear tf (1 + log tf) * smoothed idf, L2-normalized rows
  3. Truncated SVD of X (randomized algorithm, Halko et al. 2011, implemented below):  X ~ U S Vt
  4. Chunk embedding = X @ V  (equals U*S), L2-normalized
  5. Query embedding = tfidf(query) @ V, L2-normalized  ("fold-in")

Why LSA helps: SVD groups terms that co-occur ('conduction', 'metal', 'heat'), so a query can match a chunk
that shares few exact words with it. This is the classic pre-neural semantic embedding.

Same interface as the pretrained Embedder in rag.py:  encode_docs(texts), encode_query(q)
"""
import json
import math
import os
from collections import Counter

import numpy as np

from textproc import analyze


def randomized_svd(X, k, n_iter=4, oversample=10, seed=0):
    """Approximate top-k SVD of X (N x V). Returns U (N,k), S (k,), Vt (k,V)."""
    rng = np.random.default_rng(seed)
    omega = rng.standard_normal((X.shape[1], k + oversample)).astype(X.dtype)
    Q = X @ omega
    for _ in range(n_iter):                       # power iterations sharpen the spectrum
        Q, _ = np.linalg.qr(X @ (X.T @ Q))
    Q, _ = np.linalg.qr(Q)                         # orthonormal basis of the range of X
    B = Q.T @ X                                    # small (k+p x V) matrix
    Ub, S, Vt = np.linalg.svd(B, full_matrices=False)
    return (Q @ Ub)[:, :k], S[:k], Vt[:k]


def _normalize_rows(M):
    n = np.linalg.norm(M, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return M / n


class LSAEmbedder:
    def __init__(self, dims=150, min_df=2, max_features=20000):
        self.dims, self.min_df, self.max_features = dims, min_df, max_features
        self.vocab = {}     # term -> column index
        self.idf = None     # (V,)
        self.proj = None    # (V, k)  = V matrix of the SVD

    # ---------- fitting ----------
    def fit_transform(self, texts):
        docs = [analyze(t) for t in texts]
        df = Counter()
        for d in docs:
            df.update(set(d))
        terms = [t for t, c in df.most_common() if c >= self.min_df][: self.max_features]
        if len(terms) < 5:                         # tiny corpus: keep everything
            terms = [t for t, _ in df.most_common()]
        self.vocab = {t: i for i, t in enumerate(sorted(terms))}
        N, V = len(docs), len(self.vocab)
        self.idf = np.zeros(V, dtype=np.float32)
        for t, i in self.vocab.items():
            self.idf[i] = math.log((1 + N) / (1 + df[t])) + 1.0

        X = np.zeros((N, V), dtype=np.float32)
        for r, d in enumerate(docs):
            for t, c in Counter(d).items():
                j = self.vocab.get(t)
                if j is not None:
                    X[r, j] = (1.0 + math.log(c)) * self.idf[j]
        X = _normalize_rows(X)

        k = max(2, min(self.dims, N - 1, V - 1))
        _, S, Vt = randomized_svd(X, k)
        self.proj = Vt.T.astype(np.float32)        # (V, k)
        self.explained = float((S ** 2).sum() / (X ** 2).sum())
        print(f"LSA: {N} chunks, {V} terms -> {k} dims ({100 * self.explained:.0f}% of variance kept)")
        return _normalize_rows(X @ self.proj)

    # ---------- encoding ----------
    def _tfidf_project(self, text):
        out = np.zeros(self.proj.shape[1], dtype=np.float32)
        counts = Counter(t for t in analyze(text) if t in self.vocab)
        if not counts:
            return out
        w = np.array([(1.0 + math.log(c)) * self.idf[self.vocab[t]] for t, c in counts.items()], dtype=np.float32)
        idx = [self.vocab[t] for t in counts]
        w /= np.linalg.norm(w)                     # same L2 normalization as the document rows
        return w @ self.proj[idx]

    def encode_docs(self, texts):
        return _normalize_rows(np.stack([self._tfidf_project(t) for t in texts]))

    def encode_query(self, q):
        v = self._tfidf_project(q)
        n = np.linalg.norm(v)
        return v / n if n else v

    # ---------- persistence ----------
    def save(self, path):
        np.savez_compressed(path, proj=self.proj, idf=self.idf,
                            terms=np.array(sorted(self.vocab, key=self.vocab.get)))

    @classmethod
    def load(cls, path):
        z = np.load(path, allow_pickle=False)
        m = cls()
        m.proj, m.idf = z["proj"], z["idf"]
        m.vocab = {str(t): i for i, t in enumerate(z["terms"])}
        return m
