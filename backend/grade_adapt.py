"""
Grade adaptation: adjust answer complexity to the student's grade level.

Two tasks:
  1. readability(text)  → Flesch-Kincaid Grade Level and a simpler Fog-like score
                          (both computed from scratch, no NLTK)
  2. simplify(text, target_grade)  → rewrite candidate answer sentences so they
     score closer to the target grade level by:
       - preferring shorter sentences (split long ones at conjunctions)
       - substituting hard words for easier synonyms (from a grade-appropriate vocab list)
       - dropping parenthetical asides

  Since we have no LLM we cannot truly "rewrite" text, but we can:
    a) Select the subset of extractive sentences whose readability is closest to the target.
    b) Truncate very long sentences.
    c) Apply vocabulary swaps from a curated list.

This module is used by extractive.py (opt-in) and the API / Frontend layer.
"""
import math
import re
from collections import Counter

from textproc import split_sentences, tokenize


# ---------------------------------------------------------------------------
# Readability metrics (from scratch)
# ---------------------------------------------------------------------------

_VOWELS = set("aeiou")

def _count_syllables(word: str) -> int:
    """
    Approximate syllable count for an English word.
    Uses vowel-cluster counting with a few correction rules.
    Good enough for readability scoring (not transcription).
    """
    word = word.lower().rstrip("e")   # trailing silent e
    if not word:
        return 1
    syllables = len(re.findall(r"[aeiou]+", word))
    # Adjustments
    if word.endswith("le") and len(word) > 2 and word[-3] not in _VOWELS:
        syllables += 1   # "ta-ble"
    if word.endswith("ion"):
        syllables += 0   # -tion is 1 syllable; already counted as vowel cluster
    return max(1, syllables)


def readability(text: str) -> dict:
    """
    Returns a dict with:
      - flesch_kincaid_grade: Kincaid et al. grade-level formula
      - flesch_reading_ease : 0-100 (higher = easier)
      - avg_sentence_len    : words per sentence
      - avg_syllables       : syllables per word
      - estimated_grade     : simplified 0-12+ band
    """
    sentences = [s for s in split_sentences(text) if s.strip()]
    words = tokenize(text)
    if not sentences or not words:
        return {"flesch_kincaid_grade": 0, "flesch_reading_ease": 100,
                "avg_sentence_len": 0, "avg_syllables": 0, "estimated_grade": 0}

    n_sents  = len(sentences)
    n_words  = len(words)
    n_sylls  = sum(_count_syllables(w) for w in words)
    asl  = n_words / n_sents        # avg sentence length (words)
    asw  = n_sylls / n_words        # avg syllables per word

    fk_grade = 0.39 * asl + 11.8 * asw - 15.59
    fre      = 206.835 - 1.015 * asl - 84.6 * asw

    return {
        "flesch_kincaid_grade": round(max(0, fk_grade), 2),
        "flesch_reading_ease":  round(min(100, max(0, fre)), 2),
        "avg_sentence_len":     round(asl, 2),
        "avg_syllables":        round(asw, 2),
        "estimated_grade":      int(max(0, min(12, round(fk_grade)))),
    }


# ---------------------------------------------------------------------------
# Grade-appropriate vocabulary
# ---------------------------------------------------------------------------

# Difficult technical words → simpler paraphrase, indexed by target grade band.
# Grade 6 students get simpler paraphrases than Grade 7.
_SIMPLIFY_MAP = {
    "organism":        {6: "living thing", 7: "organism"},
    "evaporation":     {6: "water turning to vapour", 7: "evaporation"},
    "condensation":    {6: "vapour turning to water", 7: "condensation"},
    "precipitation":   {6: "rainfall", 7: "rainfall"},
    "photosynthesis":  {6: "food-making in plants", 7: "photosynthesis"},
    "respiration":     {6: "breathing process", 7: "respiration"},
    "decomposition":   {6: "breaking down", 7: "decomposition"},
    "transparent":     {6: "see-through", 7: "transparent"},
    "opaque":          {6: "cannot see through", 7: "opaque"},
    "translucent":     {6: "partly see-through", 7: "translucent"},
    "conductor":       {6: "material that lets heat or electricity through", 7: "conductor"},
    "insulator":       {6: "material that blocks heat or electricity", 7: "insulator"},
    "vertebrate":      {6: "animal with a backbone", 7: "vertebrate"},
    "invertebrate":    {6: "animal without a backbone", 7: "invertebrate"},
    "nutrient":        {6: "food substance", 7: "nutrient"},
    "soluble":         {6: "dissolves in water", 7: "soluble"},
    "insoluble":       {6: "does not dissolve in water", 7: "insoluble"},
    "mixture":         {6: "blend of substances", 7: "mixture"},
    "solution":        {6: "liquid with something dissolved in it", 7: "solution"},
    "germination":     {6: "seed sprouting", 7: "germination"},
    "habitat":         {6: "natural home of an animal", 7: "habitat"},
    "adaptation":      {6: "special features for survival", 7: "adaptation"},
    "reproduction":    {6: "making young ones", 7: "reproduction"},
    "fibre":           {6: "thread-like material", 7: "fibre"},
    "synthetic":       {6: "man-made", 7: "synthetic"},
    "natural":         {6: "from plants or animals", 7: "natural"},
}


def _grade_vocab_swap(sentence: str, grade: int) -> str:
    """Replace difficult words with grade-appropriate synonyms."""
    result = sentence
    for hard, grade_map in _SIMPLIFY_MAP.items():
        simpler = grade_map.get(grade, grade_map.get(7, hard))
        # Only replace if the simpler form is actually simpler
        if simpler != hard and hard in result.lower():
            result = re.sub(re.escape(hard), simpler, result, flags=re.I, count=1)
    return result


def _split_long_sentence(s: str, max_words: int = 20) -> list:
    """
    Split a sentence that is too long at natural conjunction points.
    Returns a list of shorter sentences.
    """
    words = s.split()
    if len(words) <= max_words:
        return [s]
    # Try splitting at "and", "but", "which", "because", "so"
    conjunctions = {"and", "but", "which", "because", "so", "when", "while", "although"}
    best_split = None
    best_dist  = abs(len(words) // 2)
    for i, w in enumerate(words):
        if w.lower() in conjunctions and 5 <= i <= len(words) - 5:
            dist = abs(i - len(words) // 2)
            if dist < best_dist:
                best_dist = dist
                best_split = i
    if best_split:
        left  = " ".join(words[:best_split])
        right = " ".join(words[best_split:])
        if not left.endswith("."):
            left += "."
        right = right[0].upper() + right[1:]
        return [left, right]
    # Hard truncate as last resort
    return [" ".join(words[:max_words]) + "..."]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def adapt_sentences(sentences: list, target_grade: int) -> list:
    """
    Given a list of answer sentences, return a grade-adapted version.

    Steps:
      1. Score each sentence for readability.
      2. Prefer sentences whose FK grade is within ±2 of target_grade.
      3. Apply vocabulary swaps.
      4. Split sentences that are too long.

    Returns adapted sentences (does NOT trim to a count – caller decides).
    """
    target_max_fk = target_grade + 2
    target_min_fk = max(1, target_grade - 2)

    scored = []
    for s in sentences:
        r = readability(s)
        fk = r["flesch_kincaid_grade"]
        # Prefer sentences near the target grade; score = negative distance
        grade_fit = -abs(fk - target_grade)
        scored.append((grade_fit, fk, s))

    # Sort by grade fit (descending: closest to target first)
    scored.sort(key=lambda x: -x[0])

    adapted = []
    for _, fk, s in scored:
        s_adapted = _grade_vocab_swap(s, target_grade)
        parts = _split_long_sentence(s_adapted, max_words=25 if target_grade <= 6 else 35)
        adapted.extend(parts)
    return adapted


def format_adapted_answer(raw_answer: str, grade: int, source_note: str = "") -> str:
    """
    Post-process an extractive answer string for a given grade.

    raw_answer: the full answer string from ExtractiveAnswerer.answer()
    grade: 6 or 7
    source_note: optional citation to append
    """
    if not raw_answer or "could not find" in raw_answer.lower():
        return raw_answer

    # Parse the bullet lines from ExtractiveAnswerer
    lines = raw_answer.split("\n")
    header = lines[0] if lines and not lines[0].startswith("-") else "From the textbook:"
    bullets = [l for l in lines if l.startswith("-")]

    if not bullets:
        return raw_answer

    # Extract sentences and citations
    sents, cites = [], []
    for b in bullets:
        m = re.match(r"- (.+?) \[(Class .+?)\]$", b)
        if m:
            sents.append(m.group(1).strip())
            cites.append(m.group(2))
        else:
            sents.append(b.lstrip("- ").strip())
            cites.append("")

    adapted_sents = adapt_sentences(sents, grade)

    # Rebuild output
    out_lines = [header]
    for sent, cite in zip(adapted_sents, cites + [""] * len(adapted_sents)):
        citation = f" [{cite}]" if cite else ""
        out_lines.append(f"- {sent}{citation}")

    if source_note:
        out_lines.append(source_note)

    return "\n".join(out_lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    sample = (
        "Photosynthesis is the process by which green plants prepare their own food "
        "using sunlight, carbon dioxide, and water in the presence of chlorophyll, "
        "a green pigment found in leaves. The organism absorbs solar radiation and "
        "uses it to convert inorganic molecules into organic compounds."
    )
    for grade in (6, 7):
        print(f"\n--- Grade {grade} adaptation ---")
        sents = split_sentences(sample)
        adapted = adapt_sentences(sents, grade)
        for s in adapted:
            print(" ", s)
        r = readability(sample)
        print(f"  Readability: FK={r['flesch_kincaid_grade']}, FRE={r['flesch_reading_ease']}")
