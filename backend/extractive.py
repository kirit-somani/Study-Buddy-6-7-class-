"""
Extractive answerer, no LLM: builds an answer by selecting the best sentences from retrieved chunks.

Sentence score = 0.6 * lexical + 0.4 * semantic + small rank bonus
  lexical  = idf-weighted fraction of the question's terms found in the sentence
  semantic = cosine(question, sentence) in the embedding space (LSA or pretrained), if an embedder is given
Selection: top sentences, skipping near-duplicates, then shown in textbook order.

Abstention (out-of-scope handling): coverage = idf-weighted fraction of question terms found anywhere in
the top retrieved chunks. If coverage < min_coverage, we say we could not find the answer.
  'Who won the 2011 cricket world cup?' -> terms like 'cricket' never appear in the textbook -> low coverage.
"""
import math
import re
from collections import Counter

import numpy as np

from textproc import analyze, split_sentences


# Sentences that are not answers: textbook questions, numbered headings, activity prompts, captions.
_SECTION = re.compile(r"^\d+(\.\d+)+[:\.]?\s")
_PROMPT = re.compile(
    r"^(activity|fig\.?|table|keywords?|find out|observe|collect|write|discuss|share|try|list|draw|"
    r"identify|name|think|let us|let's|recall|do you|can you|have you|what|why|how|which|who|where|when)\b",
    re.I)


def is_answer_like(s: str) -> bool:
    s = s.strip()
    return not (s.endswith("?") or _SECTION.match(s) or _PROMPT.match(s))


class ExtractiveAnswerer:
    def __init__(self, chunks, embedder=None, n_sentences=3, min_coverage=0.45):
        self.embedder, self.n, self.min_coverage = embedder, n_sentences, min_coverage
        df = Counter()
        for c in chunks:
            df.update(set(analyze(c["text"])))
        N = len(chunks)
        self.idf = {t: math.log((N + 1) / (v + 1)) + 1.0 for t, v in df.items()}
        self.unseen_idf = math.log(N + 1) + 1.0      # terms never seen in the textbook are 'rare' = informative

    def _w(self, t):
        return self.idf.get(t, self.unseen_idf)

    # ---- confidence signal -------------------------------------------------
    def coverage(self, question, hits, top=3):
        q = set(analyze(question))
        if not q:
            return 0.0
        seen = set()
        for h in hits[:top]:
            seen.update(analyze(h["text"]))
        return sum(self._w(t) for t in q & seen) / sum(self._w(t) for t in q)

    # ---- answer ------------------------------------------------------------
    def answer(self, question, hits):
        if not hits:
            return "I could not find this in the textbook."
        cov = self.coverage(question, hits)
        if cov < self.min_coverage:
            return (f"I could not find a good answer to this in the Class 6-7 science textbook "
                    f"(match confidence {cov:.2f}). Try rephrasing, or ask your teacher.")

        q_terms = set(analyze(question))
        q_mass = sum(self._w(t) for t in q_terms) or 1.0
        qvec = self.embedder.encode_query(question) if self.embedder is not None else None

        cands, seen_text = [], set()
        for rank, h in enumerate(hits):
            for pos, s in enumerate(split_sentences(h["text"])):
                if len(s.split()) < 5 or s in seen_text or not is_answer_like(s):
                    continue
                seen_text.add(s)
                terms = set(analyze(s))
                lexical = sum(self._w(t) for t in q_terms & terms) / q_mass
                cands.append({"s": s, "terms": terms, "lex": lexical, "rank": rank, "pos": pos, "h": h})
        if not cands:
            return "I could not find this in the textbook."

        if qvec is not None:
            svecs = self.embedder.encode_docs([c["s"] for c in cands])
            sims = np.maximum(svecs @ qvec, 0.0)
            for c, sim in zip(cands, sims):
                c["sem"] = float(sim)
        for c in cands:
            c["score"] = 0.6 * c["lex"] + 0.4 * c.get("sem", c["lex"]) + 0.1 / (1 + c["rank"])

        chosen = []
        for c in sorted(cands, key=lambda x: -x["score"]):
            if c["lex"] == 0 and c.get("sem", 0) < 0.2:
                continue
            if any(len(c["terms"] & d["terms"]) / max(1, len(c["terms"] | d["terms"])) > 0.6 for d in chosen):
                continue                                   # near-duplicate of one already chosen
            chosen.append(c)
            if len(chosen) == self.n:
                break
        if not chosen:
            return "I could not find a good answer to this in the textbook."

        chosen.sort(key=lambda c: (c["h"]["class"], c["h"]["chapter"], c["h"]["page"], c["pos"]))
        lines = [f'- {c["s"]} [Class {c["h"]["class"]} | {c["h"]["chapter"]} | p.{c["h"]["page"]}]'
                 for c in chosen]
        return "From the textbook:\n" + "\n".join(lines)
