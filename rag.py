"""
NCERT Science RAG, built from scratch.

Components:
  1. Loader      - extract text per page from PDFs (PyMuPDF)
  2. Chunker     - sentence-aware chunks with overlap
  3. Embedder    - sentence-transformers model (normalized vectors)
  4. VectorStore - numpy matrix + cosine similarity (dot product)
  5. BM25        - keyword search implemented by hand
  6. Hybrid      - Reciprocal Rank Fusion of vector + BM25
  7. Generator   - builds prompt from retrieved chunks, calls LLM
"""
import glob
import json
import math
import os
import re
from collections import Counter

import fitz  # PyMuPDF
import numpy as np

EMBED_MODEL = "BAAI/bge-small-en-v1.5"
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "  # bge convention


# ----------------------------------------------------------------------------
# 1. Loader
# ----------------------------------------------------------------------------
def clean_text(t: str) -> str:
    t = t.replace("-\n", "")          # join words broken across lines
    t = re.sub(r"\s+", " ", t)         # collapse whitespace/newlines
    return t.strip()


def load_pdfs(root="data"):
    """Expects data/class6/*.pdf and data/class7/*.pdf. Returns a list of page dicts."""
    pages = []
    for path in sorted(glob.glob(os.path.join(root, "class*", "*.pdf"))):
        cls = re.search(r"class(\d+)", path).group(1)
        chapter = os.path.splitext(os.path.basename(path))[0]
        with fitz.open(path) as doc:
            for i, page in enumerate(doc, 1):
                text = clean_text(page.get_text())
                if len(text.split()) < 20:  # skip near-empty / image-only pages
                    continue
                pages.append({"class": cls, "chapter": chapter, "page": i, "text": text})
    return pages


# ----------------------------------------------------------------------------
# 2. Chunker
# ----------------------------------------------------------------------------
def split_sentences(text: str):
    return [s for s in re.split(r"(?<=[.!?])\s+", text) if s]


def chunk_sentences(sentences, max_words=120, overlap_sents=1):
    chunks, cur, n = [], [], 0
    for s in sentences:
        w = len(s.split())
        if cur and n + w > max_words:
            chunks.append(" ".join(cur))
            cur = cur[-overlap_sents:] if overlap_sents else []
            n = sum(len(x.split()) for x in cur)
        cur.append(s)
        n += w
    if cur:
        chunks.append(" ".join(cur))
    return chunks


def make_chunks(pages, max_words=120, overlap_sents=1):
    out = []
    for p in pages:
        for j, c in enumerate(chunk_sentences(split_sentences(p["text"]), max_words, overlap_sents)):
            out.append({
                "id": f'{p["class"]}-{p["chapter"]}-p{p["page"]}-{j}',
                "class": p["class"],
                "chapter": p["chapter"],
                "page": p["page"],
                "text": c,
            })
    return out


# ----------------------------------------------------------------------------
# 3. Embedder
# ----------------------------------------------------------------------------
class Embedder:
    def __init__(self, model_name=EMBED_MODEL):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(model_name)

    def encode_docs(self, texts, batch_size=32):
        v = self.model.encode(texts, batch_size=batch_size, show_progress_bar=True,
                              normalize_embeddings=True)
        return np.asarray(v, dtype=np.float32)

    def encode_query(self, q):
        v = self.model.encode([QUERY_PREFIX + q], normalize_embeddings=True)
        return np.asarray(v[0], dtype=np.float32)


# ----------------------------------------------------------------------------
# 4. Vector store (brute-force cosine similarity; fine for a few thousand chunks)
# ----------------------------------------------------------------------------
class VectorStore:
    def __init__(self, vectors: np.ndarray):
        self.vectors = vectors  # (N, d), L2-normalized, so dot product == cosine

    def search(self, qvec, mask=None, k=20):
        scores = self.vectors @ qvec
        if mask is not None:
            scores = np.where(mask, scores, -np.inf)
        k = min(k, len(scores))
        idx = np.argpartition(-scores, k - 1)[:k]
        idx = idx[np.argsort(-scores[idx])]
        return [(int(i), float(scores[i])) for i in idx if np.isfinite(scores[i])]


# ----------------------------------------------------------------------------
# 5. BM25
# ----------------------------------------------------------------------------
STOP = set("a an the is are was were of in on at to for and or by with as from that this it its be".split())


def tokenize(text):
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP]


class BM25:
    def __init__(self, docs, k1=1.5, b=0.75):
        self.k1, self.b = k1, b
        self.tf = [Counter(tokenize(d)) for d in docs]
        self.dl = np.array([sum(c.values()) for c in self.tf], dtype=np.float32)
        self.avgdl = self.dl.mean() if len(docs) else 1.0
        df = Counter()
        for c in self.tf:
            df.update(c.keys())
        N = len(docs)
        self.idf = {t: math.log(1 + (N - n + 0.5) / (n + 0.5)) for t, n in df.items()}

    def scores(self, query):
        q = tokenize(query)
        s = np.zeros(len(self.tf), dtype=np.float32)
        for i, c in enumerate(self.tf):
            norm = self.k1 * (1 - self.b + self.b * self.dl[i] / self.avgdl)
            for t in q:
                f = c.get(t, 0)
                if f:
                    s[i] += self.idf[t] * f * (self.k1 + 1) / (f + norm)
        return s

    def search(self, query, mask=None, k=20):
        s = self.scores(query)
        if mask is not None:
            s = np.where(mask, s, -np.inf)
        k = min(k, len(s))
        idx = np.argpartition(-s, k - 1)[:k]
        idx = idx[np.argsort(-s[idx])]
        return [(int(i), float(s[i])) for i in idx if np.isfinite(s[i]) and s[i] > 0]


# ----------------------------------------------------------------------------
# 6. Hybrid retrieval via Reciprocal Rank Fusion
# ----------------------------------------------------------------------------
def rrf(rankings, k=60):
    """rankings: list of ranked lists of (doc_idx, score). Returns fused [(idx, score)]."""
    fused = Counter()
    for r in rankings:
        for rank, (i, _) in enumerate(r):
            fused[i] += 1.0 / (k + rank + 1)
    return sorted(fused.items(), key=lambda x: -x[1])


class RAG:
    def __init__(self, index_dir="index"):
        self.index_dir = index_dir
        self.chunks, self.store, self.bm25, self.embedder = [], None, None, None

    # ---- build / save / load ----
    def build(self, data_dir="data"):
        pages = load_pdfs(data_dir)
        self.chunks = make_chunks(pages)
        print(f"{len(pages)} pages -> {len(self.chunks)} chunks")
        self.embedder = Embedder()
        vecs = self.embedder.encode_docs([c["text"] for c in self.chunks])
        os.makedirs(self.index_dir, exist_ok=True)
        np.save(os.path.join(self.index_dir, "vectors.npy"), vecs)
        with open(os.path.join(self.index_dir, "chunks.json"), "w", encoding="utf-8") as f:
            json.dump(self.chunks, f, ensure_ascii=False)
        self._init_indexes(vecs)

    def load(self):
        vecs = np.load(os.path.join(self.index_dir, "vectors.npy"))
        with open(os.path.join(self.index_dir, "chunks.json"), encoding="utf-8") as f:
            self.chunks = json.load(f)
        self.embedder = Embedder()
        self._init_indexes(vecs)

    def _init_indexes(self, vecs):
        self.store = VectorStore(vecs)
        self.bm25 = BM25([c["text"] for c in self.chunks])

    # ---- retrieval ----
    def retrieve(self, query, k=5, cls=None, chapter=None, mode="hybrid"):
        """mode: 'dense' | 'bm25' | 'hybrid'"""
        mask = None
        if cls or chapter:
            mask = np.array([
                (cls is None or c["class"] == str(cls)) and
                (chapter is None or c["chapter"] == chapter)
                for c in self.chunks
            ])
        if mode == "dense":
            ranked = self.store.search(self.embedder.encode_query(query), mask, k=k)
        elif mode == "bm25":
            ranked = self.bm25.search(query, mask, k=k)
        elif mode == "hybrid":
            dense = self.store.search(self.embedder.encode_query(query), mask, k=20)
            sparse = self.bm25.search(query, mask, k=20)
            ranked = rrf([dense, sparse])[:k]
        else:
            raise ValueError(f"unknown mode: {mode}")
        return [self.chunks[i] for i, _ in ranked[:k]]

    # ---- generation ----
    @staticmethod
    def build_prompt(question, hits):
        ctx = "\n\n".join(
            f'[Class {h["class"]} | {h["chapter"]} | p.{h["page"]}]\n{h["text"]}' for h in hits
        )
        return (
            "You are a science tutor for school students (Class 6-7, NCERT).\n"
            "Answer the question using ONLY the context below. Use simple language.\n"
            "Cite sources inline like [Class 6 | ch03 | p.4].\n"
            "If the context does not contain the answer, say you could not find it in the textbook.\n\n"
            f"Context:\n{ctx}\n\nQuestion: {question}\nAnswer:"
        )

    def ask(self, question, k=5, cls=None, chapter=None, llm="claude"):
        hits = self.retrieve(question, k, cls, chapter)
        prompt = self.build_prompt(question, hits)
        return call_llm(prompt, llm), hits


# ----------------------------------------------------------------------------
# 7. LLM backends (plain HTTP/SDK calls, no framework)
# ----------------------------------------------------------------------------
def call_llm(prompt, backend="claude"):
    if backend == "claude":
        import anthropic  # needs ANTHROPIC_API_KEY env var
        r = anthropic.Anthropic().messages.create(
            model="claude-sonnet-5-5",
            max_tokens=800,
            messages=[{"role": "user", "content": prompt}],
        )
        return r.content[0].text
    if backend == "ollama":  # fully local: `ollama pull llama3.1`
        import requests
        r = requests.post(
            "http://localhost:11434/api/generate",
            json={"model": "llama3.1", "prompt": prompt, "stream": False},
            timeout=300,
        )
        return r.json()["response"]
    raise ValueError(f"unknown backend: {backend}")
