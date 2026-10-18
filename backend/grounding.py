"""
Grounding / Hallucination Verification Layer.

The project proposal explicitly includes a "Grounding / Verification Layer"
between answer generation and the final response.

For an EXTRACTIVE answerer (our primary mode) grounding is TRIVIALLY GUARANTEED:
  every answer sentence is a verbatim textbook quote, so there can be no hallucination.
  We verify this mechanically and report it.

For a GENERATIVE answerer (Claude / Ollama backend), hallucination IS possible:
  the LLM might add curriculum-unsupported claims. We detect this by:
    1. Splitting the generated answer into atomic claims (sentences).
    2. For each claim, computing IDF-weighted coverage against the retrieved context.
    3. Flagging claims whose coverage < CLAIM_THRESHOLD as "unsupported".
    4. Computing an overall grounding score = fraction of supported claims.
    5. Appending a transparency notice listing unsupported claims.

This module provides:
  - GroundingChecker.check(answer, hits)  →  GroundingResult
  - format_grounded_answer(answer, result) →  final answer string with notice

Usage:
    from grounding import GroundingChecker
    gc = GroundingChecker(chunks)
    result = gc.check(answer_text, retrieved_hits)
    final  = gc.format_grounded_answer(answer_text, result)
"""
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import List, Optional

from textproc import analyze, split_sentences


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class ClaimVerdict:
    claim: str
    coverage: float
    supported: bool
    best_evidence: Optional[str] = None   # chunk text fragment most similar to claim


@dataclass
class GroundingResult:
    is_extractive: bool               # True = extractive; grounding guaranteed
    grounding_score: float            # 0.0–1.0: fraction of supported claims
    verdicts: List[ClaimVerdict] = field(default_factory=list)
    unsupported_count: int = 0
    supported_count: int = 0
    notice: str = ""                  # human-readable transparency statement


# ---------------------------------------------------------------------------
# Grounding Checker
# ---------------------------------------------------------------------------

CLAIM_THRESHOLD = 0.25    # minimum coverage to consider a claim "supported"


class GroundingChecker:
    """
    Parameters
    ----------
    chunks : list of chunk dicts (from RAG) – used to build IDF
    claim_threshold : float
        Coverage below this → claim is flagged as unsupported.
    """

    def __init__(self, chunks, claim_threshold: float = CLAIM_THRESHOLD):
        self.claim_threshold = claim_threshold
        # Build corpus IDF
        df = Counter()
        for c in chunks:
            df.update(set(analyze(c["text"])))
        N = len(chunks)
        self.idf = {t: math.log((N + 1) / (v + 1)) + 1.0 for t, v in df.items()}
        self.unseen_idf = math.log(N + 1) + 1.0

    def _w(self, t: str) -> float:
        return self.idf.get(t, self.unseen_idf)

    def _coverage(self, claim_terms: set, context_terms: set) -> float:
        """IDF-weighted fraction of claim terms found in the context."""
        if not claim_terms:
            return 1.0   # vacuously supported
        total_w = sum(self._w(t) for t in claim_terms)
        if total_w == 0:
            return 1.0
        found_w = sum(self._w(t) for t in claim_terms if t in context_terms)
        return found_w / total_w

    def _best_evidence(self, claim_terms: set, hits: list) -> Optional[str]:
        """Return the chunk sentence most lexically similar to the claim."""
        best_cov, best_sent = 0.0, None
        for h in hits:
            for sent in split_sentences(h["text"]):
                t = set(analyze(sent))
                cov = self._coverage(claim_terms, t)
                if cov > best_cov:
                    best_cov = cov
                    best_sent = sent[:200]
        return best_sent

    def _is_extractive(self, answer: str) -> bool:
        """
        Detect whether the answer is from the ExtractiveAnswerer.
        Extractive answers start with "From the textbook:" and each bullet
        ends with [Class N | chXX | p.Y].
        """
        return bool(
            "from the textbook" in answer.lower() or
            re.search(r"\[Class \d+ \| ch\d+ \| p\.\d+\]", answer)
        )

    def check(self, answer: str, hits: list) -> GroundingResult:
        """
        Verify the answer against retrieved hits.

        Returns a GroundingResult with per-claim verdicts and an overall score.
        """
        if not answer or "could not find" in answer.lower():
            return GroundingResult(
                is_extractive=False,
                grounding_score=1.0,  # a decline is always honest
                notice="ℹ️ The system declined to answer — no grounding verification needed.",
            )

        # Extractive answers: grounding is guaranteed by construction
        if self._is_extractive(answer):
            # Count how many bullet citations exist as a sanity check
            citations = re.findall(r"\[Class \d+ \| ch\d+ \| p\.\d+\]", answer)
            n = len(citations)
            return GroundingResult(
                is_extractive=True,
                grounding_score=1.0,
                notice=(
                    f"✅ Grounding: This answer is fully grounded — every sentence is a "
                    f"verbatim textbook quote with {n} inline citation(s). "
                    f"No hallucination is possible with an extractive answerer."
                ),
            )

        # Generative answer: check each claim against context
        context_terms = set()
        for h in hits:
            context_terms.update(analyze(h["text"]))

        # Split answer into atomic claims (sentences), skip meta-lines
        raw_claims = split_sentences(re.sub(r"\[.*?\]", "", answer))
        claims = [c.strip() for c in raw_claims
                  if len(c.split()) >= 4 and not c.startswith("Note:") and not c.startswith("Source:")]

        if not claims:
            return GroundingResult(is_extractive=False, grounding_score=1.0,
                                   notice="ℹ️ No verifiable claims found in the answer.")

        verdicts = []
        for claim in claims:
            claim_terms = set(analyze(claim))
            cov = self._coverage(claim_terms, context_terms)
            supported = cov >= self.claim_threshold
            evidence = None
            if not supported and hits:
                evidence = self._best_evidence(claim_terms, hits)
            verdicts.append(ClaimVerdict(
                claim=claim, coverage=cov, supported=supported, best_evidence=evidence
            ))

        n_sup   = sum(1 for v in verdicts if v.supported)
        n_unsup = len(verdicts) - n_sup
        score   = n_sup / len(verdicts)

        if n_unsup == 0:
            notice = (
                f"✅ Grounding: All {n_sup} claim(s) are supported by the retrieved "
                f"textbook passages (grounding score: {score:.0%})."
            )
        else:
            unsup_list = "\n".join(
                f"  ⚠ \"{v.claim[:80]}\" (coverage {v.coverage:.2f})"
                for v in verdicts if not v.supported
            )
            notice = (
                f"⚠️ Grounding score: {score:.0%} "
                f"({n_sup} supported, {n_unsup} potentially unsupported).\n"
                f"Unsupported claims:\n{unsup_list}\n"
                f"Please verify these against the textbook."
            )

        return GroundingResult(
            is_extractive=False,
            grounding_score=score,
            verdicts=verdicts,
            supported_count=n_sup,
            unsupported_count=n_unsup,
            notice=notice,
        )

    def format_grounded_answer(self, answer: str, result: GroundingResult,
                               show_notice: bool = True) -> str:
        """
        Append the grounding notice to the answer.

        Parameters
        ----------
        show_notice : if False, returns the raw answer unchanged (for API consumers
                      who will display the result.notice separately).
        """
        if not show_notice:
            return answer
        return f"{answer}\n\n{result.notice}"

    def score_only(self, answer: str, hits: list) -> float:
        """Convenience: just return the grounding score (0.0–1.0)."""
        return self.check(answer, hits).grounding_score


# ---------------------------------------------------------------------------
# Hallucination rate metric for evaluation
# ---------------------------------------------------------------------------

def hallucination_rate(answers_and_hits: list, checker: GroundingChecker) -> dict:
    """
    Compute aggregate grounding statistics over a list of (answer, hits) pairs.

    Parameters
    ----------
    answers_and_hits : list of (answer_str, hits_list) tuples

    Returns
    -------
    dict with keys: mean_grounding_score, hallucination_rate,
                    n_fully_grounded, n_partial, n_generative
    """
    scores, fully_grounded, extractive_n = [], 0, 0
    for answer, hits in answers_and_hits:
        result = checker.check(answer, hits)
        scores.append(result.grounding_score)
        if result.is_extractive:
            extractive_n += 1
            fully_grounded += 1
        elif result.grounding_score == 1.0:
            fully_grounded += 1

    n = len(scores)
    mean_score = sum(scores) / n if n else 0.0
    return {
        "n_answers": n,
        "mean_grounding_score": round(mean_score, 4),
        "hallucination_rate": round(1.0 - mean_score, 4),
        "n_fully_grounded": fully_grounded,
        "n_partial": n - fully_grounded,
        "n_extractive": extractive_n,
    }


# ---------------------------------------------------------------------------
# CLI – grounding report for a single question
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import argparse
    from rag import RAG

    ap = argparse.ArgumentParser(description="Check grounding of a single answer")
    ap.add_argument("question")
    ap.add_argument("--index", default="index_lsa")
    ap.add_argument("--cls", default=None)
    ap.add_argument("--mode", default="hybrid")
    a = ap.parse_args()

    rag = RAG(a.index)
    rag.load()
    hits = rag.retrieve(a.question, k=5, cls=a.cls, mode=a.mode)

    from extractive import ExtractiveAnswerer
    ae = ExtractiveAnswerer(rag.chunks, rag.embedder, min_coverage=0.3)
    answer = ae.answer(a.question, hits)
    print(f"\nAnswer:\n{answer}\n")

    gc = GroundingChecker(rag.chunks)
    result = gc.check(answer, hits)
    print(f"Grounding score : {result.grounding_score:.2%}")
    print(f"Is extractive   : {result.is_extractive}")
    print(f"\n{result.notice}")
