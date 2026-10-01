"""
Text processing written from scratch: tokenizer, stopwords, light stemmer, sentence splitter.
No NLTK / spaCy. Used by the TF-IDF/LSA embedder and the extractive answerer.
"""
import re

STOPWORDS = set("""
a about above after again all also am an and any are as at be because been before being below between both
but by can could did do does doing down during each few for from further had has have having he her here hers
him his how i if in into is it its itself just me more most my no nor not now of off on once only or other our
ours out over own same she should so some such than that the their theirs them then there these they this those
through to too under until up us very was we were what when where which while who whom why will with would you
your yours yourself let us called called example write find think observe activity activities
""".split())

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?")
_SENT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z“\"(0-9])")
_VOWELS = set("aeiou")


def stem(w: str) -> str:
    """Light rule-based stemmer: plural/-ing/-ed/-ly handling, trailing-e removal.
    Not as thorough as Porter, but consistent: heat/heated/heating -> heat; group/grouping -> group."""
    if len(w) <= 3 or w.isdigit():
        return w
    if w.endswith("ies") and len(w) > 4:
        w = w[:-3] + "y"
    elif w.endswith("sses"):
        w = w[:-2]
    elif re.search(r"(ch|sh|x|z)es$", w):
        w = w[:-2]
    elif w.endswith("s") and not w.endswith(("ss", "us", "is")):
        w = w[:-1]
    for suf in ("ing", "ed"):
        if w.endswith(suf) and len(w) - len(suf) >= 3 and any(c in _VOWELS for c in w[:-len(suf)]):
            w = w[:-len(suf)]
            if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "lsz":   # running -> run
                w = w[:-1]
            break
    if w.endswith("ly") and len(w) > 5:
        w = w[:-2]
    if w.endswith("e") and len(w) > 3:                                  # make/making -> mak
        w = w[:-1]
    return w


def tokenize(text: str):
    return _TOKEN_RE.findall(text.lower())


def analyze(text: str):
    """text -> list of stemmed, stopword-free terms."""
    return [stem(t) for t in tokenize(text) if t not in STOPWORDS and len(t) > 1]


def split_sentences(text: str):
    return [s.strip() for s in _SENT_RE.split(text) if s.strip()]
