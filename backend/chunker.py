"""
Section-aware chunker using font-size heading detection.

Differences from the page-level chunker in rag.py:
  - Reads font sizes directly from PyMuPDF spans to detect section headings
    (any span whose avg font size is >= body_size + heading_delta is a heading).
  - Chunks flow ACROSS page boundaries, so a section started on p.3 and ending
    on p.4 stays in a single logical chunk.
  - Every chunk records its START page and a list of ALL pages it spans, so
    page-level retrieval metrics still work correctly.
  - Keeps the same chunk dict schema as make_chunks() (id, class, chapter, page,
    text) plus extra keys: section_title, pages_spanned.
  - Falls back gracefully to the old page-level chunker when font-size info is
    absent (e.g. scanned/image PDFs).

Usage as a drop-in replacement:
    from chunker import load_pdfs_sectioned, make_section_chunks
    pages = load_pdfs_sectioned("data")      # returns richer page dicts
    chunks = make_section_chunks(pages)

Or via main.py / eval_retrieval.py by passing --chunker section.
"""
import glob
import json
import math
import os
import re
import unicodedata
from collections import Counter

try:
    import pymupdf as fitz
except ImportError:
    import fitz

from rag import (
    HEADER_PATTERNS,
    clean_text,
    fix_invisible,
    repair_corpus,
    strip_running_lines,
)
from textproc import split_sentences


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _median(vals):
    if not vals:
        return 0.0
    s = sorted(vals)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def _extract_blocks(page_obj):
    """Return list of (text, avg_font_size, flags) per text block on the page."""
    blocks = []
    for block in page_obj.get_text("dict")["blocks"]:
        if block["type"] != 0:   # 0 = text block
            continue
        lines_text, sizes = [], []
        for line in block["lines"]:
            for span in line["spans"]:
                txt = span["text"]
                if txt.strip():
                    lines_text.append(txt)
                    sizes.append(span["size"])
        if lines_text:
            blocks.append({
                "text": " ".join(lines_text),
                "avg_size": sum(sizes) / len(sizes) if sizes else 0,
                "flags": block.get("flags", 0),
            })
    return blocks


# ---------------------------------------------------------------------------
# Section-aware PDF loader
# ---------------------------------------------------------------------------

def load_pdfs_sectioned(root="data", heading_delta=1.5):
    """
    Load PDFs and detect section headings from font size.

    Returns list of page dicts (same schema as rag.load_pdfs) plus:
        page["blocks"]: list of {"text": str, "is_heading": bool}

    heading_delta: a block whose avg_font_size >= body_size + heading_delta
                   is classified as a heading.
    """
    pages = []
    for path in sorted(glob.glob(os.path.join(root, "class*", "*.pdf"))):
        cls = re.search(r"class(\d+)", path).group(1)
        chapter = os.path.splitext(os.path.basename(path))[0]

        with fitz.open(path) as doc:
            raw_texts = [page.get_text() for page in doc]
            all_blocks = [_extract_blocks(page) for page in doc]

        cleaned_texts = strip_running_lines(raw_texts)

        # Determine the body font size for this chapter (median of all spans)
        all_sizes = [b["avg_size"] for page_blocks in all_blocks for b in page_blocks if b["avg_size"] > 0]
        body_size = _median(all_sizes) if all_sizes else 10.0
        heading_threshold = body_size + heading_delta

        for pno, (raw_t, clean_t, page_blocks) in enumerate(zip(raw_texts, cleaned_texts, all_blocks), 1):
            text = clean_text(clean_t)
            if len(text.split()) < 20:
                continue
            # Annotate each block
            annotated = []
            for b in page_blocks:
                clean_b = re.sub(r"\s+", " ", fix_invisible(b["text"])).strip()
                if not clean_b or len(clean_b.split()) < 2:
                    continue
                is_heading = b["avg_size"] >= heading_threshold
                annotated.append({"text": clean_b, "is_heading": is_heading})

            pages.append({
                "class": cls,
                "chapter": chapter,
                "page": pno,
                "text": text,
                "blocks": annotated,
            })

    return repair_corpus(pages)


# ---------------------------------------------------------------------------
# Section-aware chunker
# ---------------------------------------------------------------------------

def _chunk_sentences_with_overlap(sentences, max_words=120, overlap_sents=1):
    """Same algorithm as rag.chunk_sentences but returns list of sentence lists."""
    chunks, cur, n = [], [], 0
    for s in sentences:
        w = len(s.split())
        if cur and n + w > max_words:
            chunks.append(list(cur))
            cur = cur[-overlap_sents:] if overlap_sents else []
            n = sum(len(x.split()) for x in cur)
        cur.append(s)
        n += w
    if cur:
        chunks.append(list(cur))
    # merge tiny trailing chunk
    if len(chunks) > 1 and sum(len(s.split()) for s in chunks[-1]) < 30:
        chunks[-2].extend(chunks.pop())
    return chunks


def make_section_chunks(pages, max_words=120, overlap_sents=1):
    """
    Build chunks that span page boundaries within a section.

    Algorithm:
      1. Walk blocks in reading order across pages.
      2. When a heading block is encountered, flush the current section buffer
         and start a new section.
      3. At the end of the chapter, flush whatever is left.
      4. Each logical section is then sentence-chunked to max_words.

    Each chunk dict:
        id, class, chapter, page (first page), text,
        section_title (str | ""), pages_spanned (list[int])
    """
    # Group pages by (class, chapter)
    chapters = {}
    for p in pages:
        key = (p["class"], p["chapter"])
        chapters.setdefault(key, []).append(p)
    for v in chapters.values():
        v.sort(key=lambda p: p["page"])

    out = []
    chunk_idx = 0

    for (cls, chapter), chap_pages in sorted(chapters.items()):
        # Walk blocks across pages
        sections = []      # list of {"title": str, "sents": list[str], "pages": list[int]}
        cur_title = ""
        cur_sents = []
        cur_pages = []

        def flush():
            nonlocal cur_title, cur_sents, cur_pages
            if cur_sents:
                sections.append({
                    "title": cur_title,
                    "sents": list(cur_sents),
                    "pages": list(cur_pages),
                })
            cur_title = ""
            cur_sents = []
            cur_pages = []

        for p in chap_pages:
            blocks = p.get("blocks")
            if not blocks:
                # Fallback: treat whole page text as body
                for s in split_sentences(p["text"]):
                    cur_sents.append(s)
                    if p["page"] not in cur_pages:
                        cur_pages.append(p["page"])
                continue

            for b in blocks:
                if b["is_heading"]:
                    flush()
                    cur_title = b["text"]
                else:
                    for s in split_sentences(b["text"]):
                        s = s.strip()
                        if len(s.split()) < 4:
                            continue
                        cur_sents.append(s)
                        if p["page"] not in cur_pages:
                            cur_pages.append(p["page"])

        flush()

        # Chunk each section
        for sec in sections:
            sent_groups = _chunk_sentences_with_overlap(sec["sents"], max_words, overlap_sents)
            for sg in sent_groups:
                text = " ".join(sg)
                if not text.strip():
                    continue
                start_page = sec["pages"][0] if sec["pages"] else chap_pages[0]["page"]
                out.append({
                    "id": f"{cls}-{chapter}-s{chunk_idx}",
                    "class": cls,
                    "chapter": chapter,
                    "page": start_page,
                    "pages_spanned": list(sec["pages"]),
                    "section_title": sec["title"],
                    "text": text,
                })
                chunk_idx += 1

    return out


# ---------------------------------------------------------------------------
# Build a section-chunked index (mirrors RAG.build)
# ---------------------------------------------------------------------------

def build_section_index(data_dir="data", index_dir="index_section",
                        embedder_type="lsa", dims=150):
    """
    Build and save a section-chunked index so eval_retrieval.py can compare it
    against the page-level index.
    """
    from rag import Embedder, VectorStore, BM25
    from lsa import LSAEmbedder
    import numpy as np

    print(f"Loading PDFs (section-aware) from '{data_dir}' ...")
    pages = load_pdfs_sectioned(data_dir)
    chunks = make_section_chunks(pages)
    print(f"{len(pages)} pages -> {len(chunks)} section chunks")

    texts = [c["text"] for c in chunks]
    os.makedirs(index_dir, exist_ok=True)

    if embedder_type == "lsa":
        emb = LSAEmbedder(dims=dims)
        vecs = emb.fit_transform(texts)
        emb.save(os.path.join(index_dir, "lsa_model.npz"))
    else:
        emb = Embedder()
        vecs = emb.encode_docs(texts)

    np.save(os.path.join(index_dir, "vectors.npy"), vecs)
    with open(os.path.join(index_dir, "chunks.json"), "w", encoding="utf-8") as f:
        json.dump(chunks, f, ensure_ascii=False)
    with open(os.path.join(index_dir, "meta.json"), "w") as f:
        json.dump({"embedder": embedder_type, "chunker": "section"}, f)
    print(f"Index saved to '{index_dir}'.")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Build a section-aware chunked index")
    ap.add_argument("--data",    default="data")
    ap.add_argument("--index",   default="index_section")
    ap.add_argument("--embedder", default="lsa", choices=["lsa", "st"])
    ap.add_argument("--dims",    type=int, default=150)
    ap.add_argument("--inspect", action="store_true",
                    help="Print first 20 section chunks instead of building index")
    a = ap.parse_args()

    if a.inspect:
        pages = load_pdfs_sectioned(a.data)
        chunks = make_section_chunks(pages)
        for c in chunks[:20]:
            print(f"\n[{c['id']}] section='{c['section_title']}' pages={c['pages_spanned']}")
            print(c["text"][:300])
    else:
        build_section_index(a.data, a.index, a.embedder, a.dims)
