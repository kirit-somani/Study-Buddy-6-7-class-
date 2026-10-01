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
import unicodedata
from collections import Counter

try:
    import pymupdf as fitz  # PyMuPDF (new name)
except ImportError:
    import fitz  # older installs
import numpy as np

EMBED_MODEL = "BAAI/bge-small-en-v1.5"
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "  # bge convention


# ----------------------------------------------------------------------------
# 1. Loader
# ----------------------------------------------------------------------------
HEADER_PATTERNS = [
    r"Reprint\s*20\d\d\s*-\s*\d\d",                              # "Reprint 2026-27" on every page
    r"Curiosity\s*\|\s*Textbook of Science\s*\|\s*Grade\s*\d",   # running header/footer
]
def fix_invisible(t: str) -> str:
    """Replace invisible/format/private-use/control/combining-mark characters (bullets, zero-width
    chars, soft hyphens, stray accents...) with a space. Inside a word (lowercase on both sides) they are deleted instead."""
    t = unicodedata.normalize("NFC", t)   # compose real accents (e + ́ -> é) so only stray marks remain
    out = []
    for i, ch in enumerate(t):
        if ch not in "\n\t\r" and unicodedata.category(ch) in ("Cf", "Co", "Cc", "Cn", "Mn", "Me"):
            prev = t[i - 1] if i else " "
            nxt = t[i + 1] if i + 1 < len(t) else " "
            if not (prev.islower() and nxt.islower()):
                out.append(" ")
            continue
        out.append(ch)
    return "".join(out)


def clean_text(t: str) -> str:
    t = t.replace("-\n", "")          # join words broken across lines
    for pat in HEADER_PATTERNS:         # remove known repeated headers/footers
        t = re.sub(pat, " ", t, flags=re.I)
    t = fix_invisible(t)
    t = re.sub(r"\s+", " ", t)         # collapse whitespace/newlines
    return t.strip()


def strip_running_lines(raw_pages):
    """Remove headers/footers automatically: lines at the top/bottom of a page that repeat
    on many pages of the same PDF (e.g. the chapter title), plus bare page numbers."""
    def norm(line):
        return re.sub(r"\d+", "", line).strip().lower()

    page_lines, counter = [], Counter()
    for t in raw_pages:
        lines = [l for l in t.splitlines() if l.strip()]
        page_lines.append(lines)
        counter.update({norm(l) for l in lines[:2] + lines[-2:]})
    threshold = max(3, int(0.4 * len(raw_pages)))
    # headers are short lines; never treat long body lines as headers
    repeated = {k for k, v in counter.items() if v >= threshold and k and len(k) <= 80}

    out = []
    for lines in page_lines:
        if len(lines) < 6:              # sparse page: leave untouched rather than risk deleting content
            out.append("\n".join(lines))
            continue
        keep = []
        for i, l in enumerate(lines):
            at_edge = i < 2 or i >= len(lines) - 2
            n = norm(l)
            if at_edge and (n in repeated or n == ""):  # n == "" -> bare page number
                continue
            keep.append(l)
        out.append("\n".join(keep))
    return out


# --- repairs for PDF extraction artifacts -------------------------------------
# 1) ligature glyphs split words: "scientifi c" -> "scientific", "diff erent" -> "different"
LIG_RE = re.compile(r"\b([A-Za-z]{2,}?(?:ffi|ffl|fi|fl|ff))\s+([a-z]+)\b")
KEEP_LIG = {"off", "staff", "stiff", "cliff", "bluff", "buff", "stuff", "tariff", "puff", "sniff",
            "scoff", "cuff", "fluff", "layoff", "runoff", "takeoff", "sheriff", "wifi", "sufi", "hifi"}
# 2) missing space after sentence end: "heat it?Do you" -> "heat it? Do you"
SENT_RE = re.compile(r"([a-z][.?!])([A-Z][a-z])")
# 3) function word glued to next word: "ourown" -> "our own", "thecards" -> "the cards"
GLUE_FW = sorted(["that", "these", "this", "they", "with", "from", "have", "your", "the", "our",
                  "and", "for", "you", "are"], key=len, reverse=True)
GLUE_FW_END = ["and", "the", "for", "are", "with", "that", "this"]   # e.g. "problemsand"


def _load_dictionary():
    for p in ("/usr/share/dict/words", "/usr/share/dict/american-english"):
        if os.path.exists(p):
            with open(p, encoding="utf-8", errors="ignore") as f:
                return {w.strip().lower() for w in f}
    return set()


def repair_corpus(pages):
    """Fix extraction artifacts in place. Prints counts and examples so you can verify them."""
    lig_ex, glue_ex, sent_n = [], [], 0

    def lig(m):
        a, b = m.group(1), m.group(2)
        if a.lower() in KEEP_LIG:
            return m.group(0)
        lig_ex.append(f"{a} {b} -> {a}{b}")
        return a + b

    for p in pages:
        p["text"] = LIG_RE.sub(lig, p["text"])
        p["text"], n = SENT_RE.subn(r"\1 \2", p["text"])
        sent_n += n

    vocab = Counter(w.lower() for p in pages for w in re.findall(r"[A-Za-z]+", p["text"]))
    dictionary = _load_dictionary()  # available on macOS/Linux; makes glue-fixing much safer

    def in_dict(x):
        return x in dictionary or (x.endswith("s") and x[:-1] in dictionary)

    def glue(m):
        w, lw = m.group(0), m.group(0).lower()
        if dictionary:
            if in_dict(lw):
                return w
            known = lambda x: len(x) >= 3 and (in_dict(x) or vocab[x] >= 3)
        else:
            if vocab[lw] > 2:
                return w
            known = lambda x: len(x) >= 3 and ((len(x) >= 5 and vocab[x] >= 3) or vocab[x] >= 15)
        for fw in GLUE_FW:                                   # "ourown" -> "our own"
            if lw.startswith(fw) and known(lw[len(fw):]):
                glue_ex.append(f"{w} -> {w[:len(fw)]} {w[len(fw):]}")
                return w[:len(fw)] + " " + w[len(fw):]
        if dictionary:                                       # "problemsand" -> "problems and"
            for fw in GLUE_FW_END:
                if lw.endswith(fw) and len(lw) - len(fw) >= 4 and known(lw[:-len(fw)]):
                    glue_ex.append(f"{w} -> {w[:-len(fw)]} {w[-len(fw):]}")
                    return w[:-len(fw)] + " " + w[-len(fw):]
        return w

    for p in pages:
        p["text"] = re.sub(r"\b[A-Za-z]{6,}\b", glue, p["text"])

    print(f"Repairs: {len(lig_ex)} ligature joins, {len(glue_ex)} glued-word splits, "
          f"{sent_n} sentence-spacing fixes (dictionary {'on' if dictionary else 'off'})")
    for label, ex in (("ligature", lig_ex), ("glued", glue_ex)):
        for e in sorted(set(ex))[:8]:
            print(f"   {label}: {e}")
    return pages


def load_pdfs(root="data"):
    """Expects data/class6/*.pdf and data/class7/*.pdf. Returns a list of page dicts."""
    pages = []
    for path in sorted(glob.glob(os.path.join(root, "class*", "*.pdf"))):
        cls = re.search(r"class(\d+)", path).group(1)
        chapter = os.path.splitext(os.path.basename(path))[0]
        with fitz.open(path) as doc:
            raw = [page.get_text() for page in doc]
        for pno, t in enumerate(strip_running_lines(raw), 1):
            text = clean_text(t)
            if len(text.split()) < 20:  # skip near-empty / image-only pages
                continue
            pages.append({"class": cls, "chapter": chapter, "page": pno, "text": text})
    return repair_corpus(pages)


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
    if len(chunks) > 1 and len(chunks[-1].split()) < 30:   # avoid tiny trailing chunks
        last = chunks.pop()
        chunks[-1] += " " + last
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
        self.embedder_name, self._extractive = "st", None

    # ---- build / save / load ----
    def build(self, data_dir="data", embedder="st", dims=150):
        """embedder: 'st' = pretrained sentence-transformers | 'lsa' = from-scratch TF-IDF + LSA"""
        pages = load_pdfs(data_dir)
        self.chunks = make_chunks(pages)
        print(f"{len(pages)} pages -> {len(self.chunks)} chunks")
        texts = [c["text"] for c in self.chunks]
        os.makedirs(self.index_dir, exist_ok=True)
        if embedder == "lsa":
            from lsa import LSAEmbedder
            self.embedder = LSAEmbedder(dims=dims)
            vecs = self.embedder.fit_transform(texts)
            self.embedder.save(os.path.join(self.index_dir, "lsa_model.npz"))
        else:
            self.embedder = Embedder()
            vecs = self.embedder.encode_docs(texts)
        self.embedder_name = embedder
        np.save(os.path.join(self.index_dir, "vectors.npy"), vecs)
        with open(os.path.join(self.index_dir, "chunks.json"), "w", encoding="utf-8") as f:
            json.dump(self.chunks, f, ensure_ascii=False)
        with open(os.path.join(self.index_dir, "meta.json"), "w") as f:
            json.dump({"embedder": embedder}, f)
        self._init_indexes(vecs)

    def load(self):
        vecs = np.load(os.path.join(self.index_dir, "vectors.npy"))
        with open(os.path.join(self.index_dir, "chunks.json"), encoding="utf-8") as f:
            self.chunks = json.load(f)
        meta = os.path.join(self.index_dir, "meta.json")
        self.embedder_name = json.load(open(meta))["embedder"] if os.path.exists(meta) else "st"
        if self.embedder_name == "lsa":
            from lsa import LSAEmbedder
            self.embedder = LSAEmbedder.load(os.path.join(self.index_dir, "lsa_model.npz"))
        else:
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

    def ask(self, question, k=5, cls=None, chapter=None, llm="claude", min_coverage=0.45):
        hits = self.retrieve(question, k, cls, chapter)
        if llm == "extractive":              # from-scratch answerer, no LLM needed
            from extractive import ExtractiveAnswerer
            if self._extractive is None:
                self._extractive = ExtractiveAnswerer(self.chunks, self.embedder, min_coverage=min_coverage)
            self._extractive.min_coverage = min_coverage
            return self._extractive.answer(question, hits), hits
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
