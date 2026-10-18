"""
MCQ and short-answer question generator using cloze deletion.

No LLM. Uses:
  - Cloze deletion:  choose a key term from a sentence and blank it out.
  - Distractors:     drawn from the same chapter's vocabulary, filtered by
                     semantic similarity in LSA space (or TF-IDF cosine fallback).
  - Difficulty:      controlled by how many distractors are "close" to the answer.

Usage:
    from mcq_gen import MCQGenerator
    gen = MCQGenerator(chunks, embedder)
    mcqs = gen.generate_mcqs(chapter="ch03", grade="6", n=10)
    sas  = gen.generate_short_answer(chapter="ch03", grade="6", n=5)
"""
import math
import random
import re
from collections import Counter, defaultdict

import numpy as np

from textproc import analyze, split_sentences, stem, tokenize, STOPWORDS
from extractive import is_answer_like


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _sentence_key_term(sentence: str, idf: dict, top_n: int = 3) -> list:
    """
    Return the top-N most informative (high-IDF) content words from the sentence.
    These are candidates for blanking.
    """
    terms = [(t, idf.get(t, 0)) for t in analyze(sentence) if len(t) > 3]
    terms.sort(key=lambda x: -x[1])
    return terms[:top_n]


def _surface_form(term: str, sentence: str) -> str:
    """Find the actual surface form of a stemmed term in the sentence."""
    words = re.findall(r"[A-Za-z]+", sentence)
    for w in words:
        if stem(w.lower()) == term or w.lower() == term:
            return w
    return term


def _distractor_difficulty(ans_vec: np.ndarray, dist_vec: np.ndarray) -> float:
    """Cosine similarity between answer and distractor embeddings."""
    n1 = np.linalg.norm(ans_vec)
    n2 = np.linalg.norm(dist_vec)
    if n1 == 0 or n2 == 0:
        return 0.0
    return float(np.dot(ans_vec, dist_vec) / (n1 * n2))


# ---------------------------------------------------------------------------
# MCQ Generator
# ---------------------------------------------------------------------------

class MCQGenerator:
    """
    Parameters
    ----------
    chunks   : list of chunk dicts from RAG
    embedder : LSAEmbedder or Embedder (used for distractor selection)
    rng_seed : for reproducibility
    """

    def __init__(self, chunks, embedder=None, rng_seed=42):
        self.chunks   = chunks
        self.embedder = embedder
        self.rng      = random.Random(rng_seed)

        # Build IDF from corpus
        df = Counter()
        for c in chunks:
            df.update(set(analyze(c["text"])))
        N = len(chunks)
        self.idf = {t: math.log((N + 1) / (v + 1)) + 1.0 for t, v in df.items()}
        self.unseen_idf = math.log(N + 1) + 1.0

        # Index chunks by (class, chapter)
        self._by_chapter = defaultdict(list)
        for c in chunks:
            self._by_chapter[(c["class"], c["chapter"])].append(c)

        # Vocabulary per chapter for distractor pool
        self._chapter_vocab = {}

    def _get_chapter_vocab(self, cls, chapter):
        key = (cls, chapter)
        if key not in self._chapter_vocab:
            terms = Counter()
            for c in self._by_chapter.get(key, []):
                terms.update(t for t in analyze(c["text"]) if len(t) > 3)
            self._chapter_vocab[key] = terms
        return self._chapter_vocab[key]

    # ------------------------------------------------------------------
    # Cloze deletion
    # ------------------------------------------------------------------

    def _make_cloze(self, sentence: str, key_term: str) -> tuple:
        """
        Returns (cloze_sentence, answer_surface) where the answer word
        is replaced with '______'.
        """
        surface = _surface_form(key_term, sentence)
        # Replace first occurrence, case-insensitive
        cloze = re.sub(re.escape(surface), "______", sentence, count=1, flags=re.I)
        return cloze, surface

    # ------------------------------------------------------------------
    # Distractor selection
    # ------------------------------------------------------------------

    def _pick_distractors(self, answer_term: str, cls: str, chapter: str,
                          n: int = 3, min_sim: float = 0.1, max_sim: float = 0.85):
        """
        Select n distractors from the same chapter's vocabulary.

        Criteria:
          - Different from the answer.
          - Same part-of-speech heuristic (length similar, same suffix pattern).
          - If embedder available: cosine similarity in [min_sim, max_sim]
            (not too similar = not a synonym; not too different = still on-topic).
          - Otherwise: pick high-IDF terms that are not the answer.
        """
        vocab = self._get_chapter_vocab(cls, chapter)
        # Pool: high-IDF terms in this chapter, not the answer
        pool = sorted(
            [(t, self.idf.get(t, 0)) for t in vocab
             if t != answer_term and t != stem(answer_term) and len(t) > 3],
            key=lambda x: -x[1]
        )[:60]  # top-60 to score

        if not pool:
            return []

        if self.embedder is not None:
            # Encode answer + pool terms to find semantically close distractors
            try:
                ans_vec  = self.embedder.encode_query(answer_term)
                pool_texts = [t for t, _ in pool]
                pool_vecs  = self.embedder.encode_docs(pool_texts)
                scored = []
                for (t, idf_val), vec in zip(pool, pool_vecs):
                    sim = _distractor_difficulty(ans_vec, vec)
                    if min_sim <= sim <= max_sim:
                        scored.append((sim, t))
                scored.sort(key=lambda x: -x[0])
                distractors = [t for _, t in scored[:n]]
                if len(distractors) >= n:
                    return distractors[:n]
            except Exception:
                pass

        # Fallback: pick by IDF rank, skip if same stem as answer
        ans_stem = stem(answer_term)
        distractors = [t for t, _ in pool if stem(t) != ans_stem][:n]
        return distractors

    # ------------------------------------------------------------------
    # Generate MCQs
    # ------------------------------------------------------------------

    def generate_mcqs(self, grade: str, chapter: str = None, n: int = 10,
                      n_choices: int = 4) -> list:
        """
        Generate n MCQs for the given grade (and optionally chapter).

        Each MCQ dict:
          question, choices (list of str), answer_index (int),
          answer (str), source (chunk id), type="mcq"
        """
        # Select candidate chunks
        if chapter:
            pool = self._by_chapter.get((grade, chapter), [])
        else:
            pool = [c for c in self.chunks if c["class"] == grade]

        if not pool:
            return []

        mcqs = []
        candidates = []
        for chunk in pool:
            for sent in split_sentences(chunk["text"]):
                if not is_answer_like(sent) or len(sent.split()) < 8 or len(sent.split()) > 35:
                    continue
                key_terms = _sentence_key_term(sent, self.idf, top_n=2)
                for key_term, idf_val in key_terms:
                    if idf_val < 2.0:   # too common
                        continue
                    candidates.append((chunk, sent, key_term, idf_val))

        self.rng.shuffle(candidates)
        seen_answers = set()

        for chunk, sent, key_term, _ in candidates:
            if len(mcqs) >= n:
                break
            if key_term in seen_answers:
                continue

            cloze, surface = self._make_cloze(sent, key_term)
            if "______" not in cloze:
                continue

            distractors = self._pick_distractors(
                key_term, chunk["class"], chunk["chapter"],
                n=n_choices - 1
            )
            if len(distractors) < 2:
                continue

            choices = [surface] + distractors[:n_choices - 1]
            self.rng.shuffle(choices)
            answer_idx = choices.index(surface)
            seen_answers.add(key_term)

            mcqs.append({
                "type": "mcq",
                "question": cloze,
                "choices": choices,
                "answer_index": answer_idx,
                "answer": surface,
                "source": chunk["id"],
                "grade": chunk["class"],
                "chapter": chunk["chapter"],
                "page": chunk["page"],
            })

        return mcqs

    # ------------------------------------------------------------------
    # Generate short-answer questions (fill-in-the-blank without choices)
    # ------------------------------------------------------------------

    def generate_short_answer(self, grade: str, chapter: str = None, n: int = 5) -> list:
        """
        Generate n fill-in-the-blank short answer questions.

        Each item dict: question (cloze), answer (str), source (chunk id),
                        context (original sentence), type="short_answer"
        """
        if chapter:
            pool = self._by_chapter.get((grade, chapter), [])
        else:
            pool = [c for c in self.chunks if c["class"] == grade]

        candidates = []
        for chunk in pool:
            for sent in split_sentences(chunk["text"]):
                if not is_answer_like(sent) or not (8 <= len(sent.split()) <= 40):
                    continue
                key_terms = _sentence_key_term(sent, self.idf, top_n=1)
                if key_terms:
                    candidates.append((chunk, sent, key_terms[0][0]))

        self.rng.shuffle(candidates)
        results = []
        seen = set()
        for chunk, sent, key_term in candidates:
            if len(results) >= n:
                break
            if key_term in seen:
                continue
            cloze, surface = self._make_cloze(sent, key_term)
            if "______" not in cloze:
                continue
            seen.add(key_term)
            results.append({
                "type": "short_answer",
                "question": cloze,
                "answer": surface,
                "context": sent,
                "source": chunk["id"],
                "grade": chunk["class"],
                "chapter": chunk["chapter"],
                "page": chunk["page"],
            })
        return results


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import argparse, json as _json
    from rag import RAG

    ap = argparse.ArgumentParser()
    ap.add_argument("--index", default="index_lsa")
    ap.add_argument("--grade", default="6", choices=["6", "7"])
    ap.add_argument("--chapter", default=None)
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--type", default="mcq", choices=["mcq", "short_answer"])
    a = ap.parse_args()

    rag = RAG(a.index)
    rag.load()
    gen = MCQGenerator(rag.chunks, rag.embedder)

    if a.type == "mcq":
        items = gen.generate_mcqs(a.grade, a.chapter, a.n)
    else:
        items = gen.generate_short_answer(a.grade, a.chapter, a.n)

    for i, item in enumerate(items, 1):
        print(f"\n[{i}] Q: {item['question']}")
        if item["type"] == "mcq":
            for j, ch in enumerate(item["choices"]):
                marker = "✓" if j == item["answer_index"] else " "
                print(f"   {marker} {chr(65+j)}) {ch}")
        else:
            print(f"   Answer: {item['answer']}")
        print(f"   Source: {item['source']}")
