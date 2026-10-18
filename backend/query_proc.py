"""
Query classification and expansion (no LLM, no external API).

Three tasks:
  1. classify_query(q)   → "direct" | "why_how" | "comparison" | "multi_concept" | "out_of_scope"
  2. expand_query(q)     → list of alternative phrasings / synonym injections
  3. QueryProcessor      → wraps both and integrates with RAG.retrieve()

Classifier: rule-based signals + a tiny Naive Bayes trained on benchmark labels
(if a benchmark exists; otherwise pure rules).

Expander: vocabulary-driven synonym substitution + question reformulation rules
built entirely from the corpus vocabulary and a hand-written synonym list.
No WordNet, no external dictionary.

Usage:
    from query_proc import QueryProcessor
    qp = QueryProcessor(chunks, embedder)
    q_type, expanded = qp.process("What causes rain?")
"""
import json
import math
import os
import re
from collections import Counter, defaultdict

from textproc import analyze, split_sentences, tokenize


# ---------------------------------------------------------------------------
# Synonym table (science domain, curated by hand)
# ---------------------------------------------------------------------------
SYNONYMS = {
    # Physics / chemistry
    "heat":        ["thermal energy", "warmth", "temperature"],
    "light":       ["radiation", "luminous", "illumination"],
    "sound":       ["noise", "vibration", "acoustic"],
    "force":       ["push", "pull", "pressure"],
    "motion":      ["movement", "velocity", "speed"],
    "energy":      ["power", "work"],
    "water":       ["liquid", "H2O"],
    "air":         ["atmosphere", "gas", "oxygen", "nitrogen"],
    "material":    ["substance", "matter", "element"],
    "change":      ["transform", "convert", "alter"],
    "separate":    ["filter", "sieve", "distil", "evaporate", "decant"],
    "dissolve":    ["soluble", "solution", "mix"],
    "solid":       ["rigid", "hard"],
    "liquid":      ["fluid", "water"],
    "gas":         ["vapour", "steam", "air"],
    # Biology
    "plant":       ["vegetation", "flora", "tree", "shrub"],
    "animal":      ["creature", "organism", "fauna"],
    "food":        ["nutrition", "diet", "nutrient"],
    "body":        ["organism", "living thing"],
    "cell":        ["basic unit", "smallest unit"],
    "root":        ["underground part"],
    "leaf":        ["leaves", "blade"],
    "flower":      ["blossom", "bloom"],
    "seed":        ["grain", "embryo"],
    "photosynthesis": ["food making", "food preparation in plants"],
    "respiration": ["breathing", "gas exchange"],
    "disease":     ["illness", "infection", "disorder"],
    "microorganism": ["microbe", "bacteria", "virus", "fungi"],
    # Earth science
    "soil":        ["earth", "ground", "land"],
    "water":       ["rain", "river", "ocean", "sea"],
    "rock":        ["stone", "mineral"],
    "weather":     ["climate", "atmosphere"],
    "rain":        ["precipitation", "rainfall", "shower"],
}

# Flat reverse: synonym -> canonical
_SYN_REV = {}
for canon, syns in SYNONYMS.items():
    for s in syns:
        _SYN_REV[s.lower()] = canon


# ---------------------------------------------------------------------------
# Query classifier
# ---------------------------------------------------------------------------

# Patterns for rule-based classification
_WHY_HOW = re.compile(
    r"^(why|how|explain|what causes?|what makes?|reason for|cause of|mechanism|due to)", re.I)
_COMPARISON = re.compile(
    r"\b(differ(ence)?|compar|versus|vs\.?|distinguish|contrast|between .+ and|similarity|alike|unlike)\b", re.I)
_MULTI = re.compile(r"\b(also|and|both|as well as|along with)\b", re.I)
_DIRECT = re.compile(
    r"^(what is|what are|define|name|list|which|state|give|who|when|where)\b", re.I)

_TYPE_ORDER = ["comparison", "why_how", "multi_concept", "direct"]


def _rule_classify(q: str) -> str:
    q = q.strip()
    if _COMPARISON.search(q):
        return "comparison"
    if _WHY_HOW.match(q):
        return "why_how"
    # Multi-concept: two question marks or a long question with "and"
    if q.count("?") > 1 or (len(q.split()) > 18 and _MULTI.search(q)):
        return "multi_concept"
    if _DIRECT.match(q):
        return "direct"
    return "direct"   # conservative default


class NaiveBayesClassifier:
    """Tiny multinomial NB trained from benchmark data."""

    def __init__(self):
        self.log_prior = {}     # class -> log P(c)
        self.log_like  = {}     # class -> {token: log P(w|c)}
        self.classes   = []

    def fit(self, texts, labels):
        count = Counter(labels)
        N = len(labels)
        self.classes = sorted(count)
        self.log_prior = {c: math.log(count[c] / N) for c in self.classes}
        word_counts = {c: Counter() for c in self.classes}
        for t, l in zip(texts, labels):
            word_counts[l].update(tokenize(t))
        self.log_like = {}
        V = len(set(w for c in word_counts for w in word_counts[c]))
        for c in self.classes:
            total = sum(word_counts[c].values()) + V
            self.log_like[c] = defaultdict(lambda: math.log(1.0 / total))
            for w, n in word_counts[c].items():
                self.log_like[c][w] = math.log((n + 1) / total)

    def predict(self, text):
        tokens = tokenize(text)
        scores = {c: self.log_prior[c] + sum(self.log_like[c][t] for t in tokens)
                  for c in self.classes}
        return max(scores, key=scores.get)

    def save(self, path):
        # Convert defaultdicts to regular dicts for JSON
        data = {
            "log_prior": self.log_prior,
            "log_like": {c: dict(self.log_like[c]) for c in self.classes},
            "classes": self.classes,
        }
        with open(path, "w") as f:
            json.dump(data, f)

    @classmethod
    def load(cls, path):
        with open(path) as f:
            data = json.load(f)
        obj = cls()
        obj.classes    = data["classes"]
        obj.log_prior  = data["log_prior"]
        obj.log_like   = {}
        for c, wmap in data["log_like"].items():
            d = defaultdict(lambda: math.log(1e-9))
            d.update(wmap)
            obj.log_like[c] = d
        return obj


_DIR = os.path.dirname(os.path.abspath(__file__))
_NB_MODEL_PATH = os.path.join(_DIR, "query_classifier_nb.json")
if not os.path.exists(_NB_MODEL_PATH):
    _NB_MODEL_PATH = "query_classifier_nb.json"


def train_classifier_from_benchmark(bench_path="benchmark/benchmark.jsonl"):
    """Train NB classifier from verified benchmark items and save to disk."""
    try:
        from benchmark import load_jsonl
    except ImportError:
        from backend.benchmark import load_jsonl
    items = [i for i in load_jsonl(bench_path) if i.get("verified") and i.get("type")]
    if len(items) < 20:
        return None
    nb = NaiveBayesClassifier()
    nb.fit([i["question"] for i in items], [i["type"] for i in items])
    nb.save(_NB_MODEL_PATH)
    print(f"[query_proc] NB classifier trained on {len(items)} items, saved to {_NB_MODEL_PATH}")
    return nb


def classify_query(q: str, nb: NaiveBayesClassifier = None) -> str:
    """
    Classify a query as one of: direct, why_how, comparison, multi_concept, out_of_scope.
    Uses NB if available, falls back to rules, then returns rule result.
    """
    rule_result = _rule_classify(q)
    if nb is not None:
        nb_result = nb.predict(q)
        # Combine: rules win on strong signals (comparison, multi_concept, why_how)
        if rule_result in ("comparison", "multi_concept"):
            return rule_result
        if rule_result == "why_how":
            return "why_how"
        return nb_result    # NB wins for ambiguous direct vs others
    return rule_result


# ---------------------------------------------------------------------------
# Query expander
# ---------------------------------------------------------------------------

def expand_query(q: str, corpus_vocab: set = None) -> list:
    """
    Return a list of expanded query strings (including the original).

    Strategies:
      1. Synonym substitution: replace key terms with textbook synonyms.
      2. Question reformulation: "What is X?" -> "Define X" / "Explain X".
      3. Stemming broadening: use the corpus-filtered stem form.
    """
    expansions = [q]

    # 1. Synonym substitution
    q_lower = q.lower()
    syn_q = q_lower
    changed = False
    for phrase, canon in _SYN_REV.items():
        if phrase in q_lower and canon != phrase:
            syn_q = syn_q.replace(phrase, canon)
            changed = True
    if changed and syn_q != q_lower:
        expansions.append(syn_q)

    # Also expand canonical forms to their synonyms
    for canon, syns in SYNONYMS.items():
        if canon in q_lower:
            for syn in syns[:2]:  # limit to 2 synonyms per term
                alt = q_lower.replace(canon, syn)
                if alt not in expansions:
                    expansions.append(alt)

    # 2. Question reformulation
    reformulations = []
    m = re.match(r"^What (?:is|are) (.+?)\??$", q, re.I)
    if m:
        subj = m.group(1).strip()
        reformulations += [f"Define {subj}.", f"Explain {subj}.", f"Describe {subj}."]

    m = re.match(r"^Why (.+?)\??$", q, re.I)
    if m:
        reformulations.append(f"What is the reason that {m.group(1).strip()}?")
        reformulations.append(f"Explain the cause of {m.group(1).strip()}.")

    m = re.match(r"^How (?:does|do|is|are) (.+?)\??$", q, re.I)
    if m:
        reformulations.append(f"Explain the process of {m.group(1).strip()}.")
        reformulations.append(f"Describe how {m.group(1).strip()} works.")

    # Filter reformulations to those whose terms appear in the corpus vocab
    if corpus_vocab:
        for r in reformulations:
            terms = set(analyze(r))
            if terms & corpus_vocab:  # at least one term in corpus
                expansions.append(r)
    else:
        expansions.extend(reformulations)

    # Deduplicate while preserving order
    seen, out = set(), []
    for e in expansions:
        key = e.lower().strip()
        if key not in seen:
            seen.add(key)
            out.append(e)
    return out


# ---------------------------------------------------------------------------
# Follow-up question handling
# ---------------------------------------------------------------------------

_FOLLOW_UP = re.compile(
    r"^(can you (?:tell me )?more|elaborate|explain (?:more|further|that|this)|"
    r"what do you mean|clarify|go on|continue|and (then|also|what)|"
    r"what about|tell me more|"
    r"can you (?:give|show|tell)(?: me)?(?: an?)?(?: everyday)?(?: real[- ]world)? example|"
    r"give (?:me )?(?:an? )?(?:everyday )?(?:real[- ]world )?example|"
    r"example please|give an example|another example|"
    r"why (?:is that|so)|how so|ok but|but why|so what|so how)\b",
    re.I)


def is_follow_up(q: str) -> bool:
    """True if the question looks like a follow-up needing conversation context."""
    q_str = q.strip()
    if bool(_FOLLOW_UP.match(q_str)):
        return True
    if re.search(r"\b(?:real[- ]world|everyday)\s+example\b", q_str, re.I):
        return True
    return len(q_str.split()) <= 4


def resolve_follow_up(q: str, history: list) -> str:
    """
    Attempt to resolve a follow-up question by prepending context from the
    last exchange. history = list of (question, answer) tuples (most recent last).
    """
    if not history:
        return q
    last_q, last_a = history[-1]
    # Check if q already quotes something
    quoted = re.findall(r'"([^"]+)"|\'([^\']+)\'', q)
    if quoted:
        inner = " ".join([g[0] or g[1] for g in quoted if g[0] or g[1]])
        if len(inner.split()) >= 2:
            inner_clean = re.sub(r"[*_~`]", " ", inner)
            inner_clean = re.sub(r"\s+", " ", inner_clean).strip()
            return f"{inner_clean} example"

    # Extract the subject phrase from the last question
    m = re.search(r"(?:what (?:is|are)|why|how|explain|define)\s+(.+?)(?:\?|$)", last_q, re.I)
    if m:
        subject = m.group(1).strip()
        return f"{subject} {q}"
    return f"{last_q[:60]} {q}"


# ---------------------------------------------------------------------------
# Integrated QueryProcessor
# ---------------------------------------------------------------------------

class QueryProcessor:
    """
    Wraps query classification and expansion.

    Parameters
    ----------
    chunks   : corpus chunks (to build vocab for expansion filtering)
    embedder : optional, not used directly here
    bench_path: if given, train/load NB classifier from benchmark
    """

    def __init__(self, chunks, embedder=None, bench_path="benchmark/benchmark.jsonl"):
        self.embedder = embedder
        self.corpus_vocab = set(
            t for c in chunks for t in analyze(c["text"])
        )
        # Load or train NB classifier
        self.nb = None
        if os.path.exists(_NB_MODEL_PATH):
            try:
                self.nb = NaiveBayesClassifier.load(_NB_MODEL_PATH)
                print(f"[query_proc] Loaded NB classifier from {_NB_MODEL_PATH}")
            except Exception:
                pass
        if self.nb is None and os.path.exists(bench_path):
            self.nb = train_classifier_from_benchmark(bench_path)

        self._history = []   # list of (question, answer)

    def process(self, q: str) -> tuple:
        """
        Returns (q_type, expanded_queries) where expanded_queries[0] is the best query to use.
        """
        # Handle follow-ups
        if is_follow_up(q) and self._history:
            q = resolve_follow_up(q, self._history)

        q_type = classify_query(q, self.nb)
        expanded = expand_query(q, self.corpus_vocab)
        return q_type, expanded

    def record(self, question: str, answer: str):
        """Record an exchange in history for follow-up resolution."""
        self._history.append((question, answer))
        if len(self._history) > 10:
            self._history.pop(0)

    def reset_history(self):
        self._history.clear()


# ---------------------------------------------------------------------------
# CLI for quick testing
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import sys
    q = " ".join(sys.argv[1:]) or "Why do plants need sunlight?"
    q_type = classify_query(q)
    expanded = expand_query(q)
    print(f"Type    : {q_type}")
    print(f"Original: {q}")
    for i, e in enumerate(expanded[1:], 1):
        print(f"Expand {i}: {e}")
