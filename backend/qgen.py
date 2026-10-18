"""
Rule-based benchmark question generator (no LLM). Built from sentence patterns.

For every textbook sentence we try these rules:
  called      "X is called Y."              -> "What is X called?"  /  "What is meant by Y?"
  define      "X is/are <description>."     -> "What is/are X?"
  purpose     "X is used to Y."             -> "What is X used for?"   |  "We use X to Y." -> "What do we use to Y?"
  causal      "A because/due to B."         -> "Why is it that A?"
  effect      "A leads to / causes / results in B." -> "What does A lead to?"
  how         "A can be <done> by B."       -> "How can A be <done>?"
  classify    "A can be grouped into B."    -> "Into which groups can A be grouped?"
Then two pair builders (different pages, same chapter):
  comparison     "What is the difference between X and Y?"        (from two 'define' sentences)
  multi_concept  "<question 1> Also, <question 2>"                (answer needs two pages)

Quality guards:
  - sentence filters (no headings, no pronoun starts, no figure references, 7-32 words)
  - SPECIFICITY filter: a question must contain a term that appears in at most `max_df` chunks,
    so the gold page is (nearly) the only right answer. This keeps the benchmark fair, but it also
    favours keyword search (BM25), because rare words are exactly what BM25 matches. Report this limitation.

Rules cannot write genuine application / paraphrased questions: add ~50 by hand with
    python benchmark.py add
"""
import math
import random
import re
from collections import Counter, defaultdict

from extractive import is_answer_like
from textproc import analyze, split_sentences

SKIP_START = re.compile(
    r"^(they|these|those|this|that|it|its|their|such|he|she|you|there|here|then|also|however|thus|"
    r"therefore|so|but|and|or|because|if|when|while|after|before|since|although|both|each|some|many|"
    r"most|all|another|other|one|first|second|next|finally|hence|moreover)\b", re.I)
BAD_DEF_START = re.compile(
    r"^(found|seen|present|located|made|called|known|used|given|shown|needed|required|available|able|"
    r"more|less|also|not|often|always|usually|sometimes|very|important|necessary|helpful|useful|"
    r"different|various|similar|same|many|several|one|two|three|a lot|true|false|possible)\b", re.I)
VERBISH = {"can", "may", "will", "should", "do", "does", "did", "have", "has", "had", "were", "was",
           "must", "could", "would", "get", "gets"}
PARTICIPLES = {"separated", "obtained", "prepared", "measured", "detected", "tested", "removed", "produced",
               "made", "found", "identified", "observed", "reduced", "prevented", "conserved", "protected",
               "controlled", "saved", "cleaned", "purified", "seen", "done", "stored", "changed", "formed",
               "reused", "recycled", "preserved", "avoided", "checked", "compared", "demonstrated"}


class QGen:
    def __init__(self, chunks, max_df=10, seed=42):
        self.chunks, self.max_df, self.rng = chunks, max_df, random.Random(seed)
        self.df = Counter()
        lower, cap_mid = set(), set()
        for c in chunks:
            self.df.update(set(analyze(c["text"])))
            lower.update(re.findall(r"\b[a-z][a-z\-]+\b", c["text"]))
            for sent in split_sentences(c["text"]):
                cap_mid.update(re.findall(r"(?<=[a-z,;] )[A-Z][a-z]+", sent))   # capitalized mid-sentence = proper noun
        self.lower_vocab, self.cap_mid = lower, cap_mid

    # ---------- helpers ----------
    def lf(self, phrase):
        """lower-case the first word unless it looks like a proper noun"""
        phrase = phrase.strip(" ,;:'\"“”‘’")
        first, _, rest = phrase.partition(" ")
        if first[:1].isupper() and (first.lower() in self.lower_vocab or first not in self.cap_mid):
            first = first[0].lower() + first[1:]
        return (first + " " + rest).strip()

    @staticmethod
    def wc(s):
        return len(s.split())

    def specific(self, key_text):
        terms = set(analyze(key_text))
        return bool(terms) and min(self.df[t] for t in terms) <= self.max_df

    @staticmethod
    def sentence_ok(s):
        n = len(s.split())
        return (7 <= n <= 32 and s[0].isupper() and s.endswith(".") and ":" not in s
                and is_answer_like(s) and not re.search(r"\b(Fig|Table|Activity|See|see)\b", s)
                and (not SKIP_START.match(s) or s.startswith("We ")))

    # ---------- rules: each returns a list of (rule, type, question, key_text) ----------
    def rules(self, s):
        out, lf = [], self.lf
        body = s[:-1]

        m = re.match(r"^(?P<d>.+?) (?P<v>is|are) (?:also |commonly |often )?(?:called|known as|termed) (?P<t>[^,]+)$", body)
        if m and self.wc(m["d"]) >= 3 and body.count(",") <= 2:
            out.append(("called", "direct", f"What {m['v']} {lf(m['d'])} called?", m["d"]))
            if self.wc(m["t"]) <= 3:
                out.append(("called", "direct", f"What is meant by {lf(m['t'])}?", m["t"] + " " + m["t"]))

        m = re.match(r"^(?P<x>(?:The |A |An )?[A-Za-z][A-Za-z\- ]{2,35}?) (?P<v>is|are) (?P<p>.+)$", body)
        if (m and 1 <= self.wc(m["x"]) <= 4 and self.wc(m["p"]) >= 3 and not BAD_DEF_START.match(m["p"])
                and not VERBISH & set(m["x"].lower().split()) and not m["x"].lower().endswith(" that")):
            out.append(("define", "direct", f"What {m['v']} {lf(m['x'])}?", m["x"]))

        m = re.match(r"^(?P<x>.+?) (?P<v>is|are) used (?P<w>to|for) (?P<y>.+)$", body)
        if m and 1 <= self.wc(m["x"]) <= 7:
            out.append(("purpose", "direct", f"What {m['v']} {lf(m['x'])} used for?", m["x"]))
        m = re.match(r"^We (?:use|used) (?P<x>.+?) (?P<w>to|for) (?P<y>.+)$", body)
        if m and self.wc(m["y"]) <= 10:
            out.append(("purpose", "direct", f"What do we use {m['w']} {m['y']}?", m["y"]))

        m = re.match(r"^(?P<e>.+?),? (?:because|since|due to|as a result of|owing to) (?P<c>.+)$", body)
        if m and 4 <= self.wc(m["e"]) <= 20 and self.wc(m["c"]) >= 3:
            out.append(("causal", "why_how", f"Why is it that {lf(m['e'])}?", m["e"]))

        m = re.match(r"^(?P<c>.+?) (?P<v>results? in|leads? to|causes?|resulted in|led to) (?P<e>.+)$", body)
        if m and 3 <= self.wc(m["c"]) <= 14 and self.wc(m["e"]) >= 2:
            verb = {"results in": "result in", "result in": "result in", "resulted in": "result in",
                    "leads to": "lead to", "lead to": "lead to", "led to": "lead to",
                    "causes": "cause", "cause": "cause"}[m["v"]]
            out.append(("effect", "why_how", f"What does {lf(m['c'])} {verb}?", m["c"]))

        m = re.match(r"^(?P<x>.+?) can be (?P<p>\w+)(?P<f> from [^,]+?)? (?:by|using|with|through) (?P<m>.+)$", body)
        if m and m["p"] in PARTICIPLES and 1 <= self.wc(m["x"]) <= 8:
            out.append(("how", "why_how", f"How can {lf(m['x'])} be {m['p']}{m['f'] or ''}?", m["x"] + " " + m["p"]))

        m = re.match(r"^(?P<x>.+?) can be (?P<p>grouped|classified|divided|sorted|categorised|categorized) into (?P<l>.+)$", body)
        if m and 1 <= self.wc(m["x"]) <= 8:
            out.append(("classify", "direct", f"Into which groups can {lf(m['x'])} be {m['p']}?", m["x"] + " " + m["p"]))
        return out

    # ---------- candidate pool ----------
    def candidates(self):
        seen, cands = set(), []
        for c in self.chunks:
            for s in split_sentences(c["text"]):
                key = (c["class"], c["chapter"], c["page"], s)
                if key in seen or not self.sentence_ok(s):
                    continue
                seen.add(key)
                for rule, qtype, q, key_text in self.rules(s):
                    if self.specific(key_text):
                        n = self.wc(s)
                        cands.append({"rule": rule, "type": qtype, "question": q[0].upper() + q[1:],
                                      "expected_answer": s, "chunk": c,
                                      "difficulty": "easy" if n <= 14 else "medium" if n <= 22 else "hard"})
        # drop duplicate questions
        uniq, seen_q = [], set()
        for c in cands:
            if c["question"] not in seen_q:
                seen_q.add(c["question"])
                uniq.append(c)
        return uniq

    # ---------- selection ----------
    def generate(self, n):
        pool = self.candidates()
        by_rule = defaultdict(list)
        for c in pool:
            by_rule[c["rule"]].append(c)
        for v in by_rule.values():
            self.rng.shuffle(v)
        print("candidates per rule:", {k: len(v) for k, v in sorted(by_rule.items())})

        n_pairs = int(round(n * 0.25))
        n_cmp, n_multi = int(round(n_pairs * 0.2)), n_pairs - int(round(n_pairs * 0.2))
        n_single = n - n_pairs
        chapters = {(c["chunk"]["class"], c["chunk"]["chapter"]) for c in pool}
        cap = math.ceil(2.0 * n_single / max(1, len(chapters)))   # spread across chapters
        weights = {"called": .16, "define": .20, "purpose": .14, "causal": .20, "effect": .10, "how": .10, "classify": .10}

        singles, per_chapter, used, used_sent = [], Counter(), set(), set()
        while len(singles) < n_single and any(by_rule.values()):
            avail = [r for r in by_rule if by_rule[r]]
            rule = self.rng.choices(avail, weights=[weights.get(r, .1) for r in avail])[0]
            c = by_rule[rule].pop()
            ch = (c["chunk"]["class"], c["chunk"]["chapter"])
            if per_chapter[ch] >= cap or c["expected_answer"] in used_sent:
                continue
            used_sent.add(c["expected_answer"])
            per_chapter[ch] += 1
            singles.append(c)
            used.add(c["question"])

        rest = [c for v in by_rule.values() for c in v
                if c["question"] not in used and c["expected_answer"] not in used_sent]
        self.rng.shuffle(rest)
        pairs = self._pairs(rest, n_cmp, n_multi)
        items = [self._item(c) for c in singles] + pairs
        self.rng.shuffle(items)
        return items

    @staticmethod
    def _gold(*chunks):
        seen, out = set(), []
        for c in chunks:
            k = (c["class"], c["chapter"], c["page"])
            if k not in seen:
                seen.add(k)
                out.append({"class": k[0], "chapter": k[1], "page": k[2]})
        return out

    def _item(self, c):
        ch = c["chunk"]
        return {"question": c["question"], "type": c["type"], "grade": ch["class"], "chapter": ch["chapter"],
                "difficulty": c["difficulty"], "expected_answer": c["expected_answer"],
                "gold": self._gold(ch), "answerable": True, "verified": False, "rule": c["rule"]}

    def _pairs(self, rest, n_cmp, n_multi):
        items, used = [], set()
        by_chapter = defaultdict(list)
        for c in rest:
            by_chapter[(c["chunk"]["class"], c["chunk"]["chapter"])].append(c)

        def pick_pair(cands):
            self.rng.shuffle(cands)
            best, best_score = None, -1.0
            for i, a in enumerate(cands[:60]):
                ta = set(analyze(a["expected_answer"]))
                for b in cands[i + 1:60]:
                    if (a["chunk"]["page"] == b["chunk"]["page"] or a["question"] in used or b["question"] in used
                            or a["expected_answer"] == b["expected_answer"]):
                        continue
                    tb = set(analyze(b["expected_answer"]))
                    score = len(ta & tb) / max(1, len(ta | tb))      # Jaccard overlap = topical relatedness
                    if score > best_score:
                        best, best_score = (a, b), score
            if best:
                used.update([best[0]["question"], best[1]["question"]])
            return best

        # comparison: two 'define' questions in one chapter -> "difference between X and Y"
        for chapter, cands in list(by_chapter.items()):
            if len([i for i in items if i["type"] == "comparison"]) >= n_cmp:
                break
            defs = [c for c in cands if c["rule"] == "define"]
            p = pick_pair(defs) if len(defs) >= 2 else None
            if p:
                a, b = p
                xa = re.sub(r"^What (is|are) ", "", a["question"])[:-1]
                xb = re.sub(r"^What (is|are) ", "", b["question"])[:-1]
                items.append({"question": f"What is the difference between {xa} and {xb}?", "type": "comparison",
                              "grade": a["chunk"]["class"], "chapter": a["chunk"]["chapter"], "difficulty": "medium",
                              "expected_answer": a["expected_answer"] + " " + b["expected_answer"],
                              "gold": self._gold(a["chunk"], b["chunk"]), "answerable": True,
                              "verified": False, "rule": "compare"})
        # multi-concept: two different questions from one chapter, asked together
        chapters = list(by_chapter)
        tries = 0
        while len([i for i in items if i["type"] == "multi_concept"]) < n_multi and chapters and tries < 50 * max(1, n_multi):
            tries += 1
            cands = by_chapter[self.rng.choice(chapters)]
            if len(cands) < 2:
                continue
            p = pick_pair(list(cands))
            if p:
                a, b = p
                q2 = b["question"][0].lower() + b["question"][1:]
                items.append({"question": f"{a['question']} Also, {q2}", "type": "multi_concept",
                              "grade": a["chunk"]["class"], "chapter": a["chunk"]["chapter"], "difficulty": "hard",
                              "expected_answer": a["expected_answer"] + " " + b["expected_answer"],
                              "gold": self._gold(a["chunk"], b["chunk"]), "answerable": True,
                              "verified": False, "rule": "multi"})
        return items


def generate_questions(chunks, n=400, seed=42, max_df=10):
    return QGen(chunks, max_df=max_df, seed=seed).generate(n)


# ------------------------------------------------------------------------------------------------
# Out-of-scope questions, hand-written (no LLM). Used to calibrate the "I can't find this" threshold.
OOS_QUESTIONS = [
    # advanced science, far beyond Grade 6-7
    "How does quantum entanglement work?", "What is the Schrodinger equation?",
    "Explain the mechanism of CRISPR gene editing.", "What is the Heisenberg uncertainty principle?",
    "How do black holes bend spacetime?", "What is the difference between mitosis and meiosis in detail with phases?",
    "Explain the Krebs cycle step by step.", "What is Le Chatelier's principle?",
    "How does a nuclear fission reactor produce electricity?", "What is the Higgs boson?",
    "Derive the formula for kinetic energy.", "What is the SN1 reaction mechanism?",
    "How do transistors work inside a computer chip?", "What are Maxwell's equations?",
    "Explain how mRNA vaccines train the immune system.", "What is dark matter?",
    "How is the Hubble constant measured?", "What is the structure of DNA polymerase?",
    "Explain the Bohr model with energy level calculations.", "What is Avogadro's number and how is it derived?",
    # non-science topics
    "Who won the 2011 cricket world cup?", "What is the capital of Australia?",
    "How do I solve a quadratic equation?", "Write a poem about the monsoon.",
    "Who was the first prime minister of India?", "Translate 'good morning' into French.",
    "What is the plot of the Ramayana?", "Which movie won the most awards last year?",
    "How do I make pasta?", "What are the rules of chess?",
    "Explain the causes of the French Revolution.", "What is the GDP of India?",
    "How do I learn to play the guitar?", "Who is the best footballer in the world?",
    "What is the Pythagoras theorem?", "Give me a recipe for chocolate cake.",
    "What is the meaning of the word 'serendipity'?", "How do I write an application for leave?",
    "Which is the longest river in Asia?", "Who wrote the Indian national anthem?",
    # real-time or personal information
    "What is the weather in Delhi today?", "What will the stock market do tomorrow?",
    "What is my marks in the last science test?", "What time is it right now?",
    "Is school open tomorrow?", "What is the price of petrol today?",
    "Who is the current president of the USA?", "What is the latest news about ISRO?",
    "Will it rain this weekend?", "How many followers does my favourite YouTuber have?",
    # applied or technical topics outside the textbook
    "How do I build a robot with Arduino?", "How do I reset my Instagram password?",
    "What medicine should I take for a headache?", "How do I install Python on my laptop?",
    "How do airplanes fly using Bernoulli's principle?", "What is the best diet to lose weight fast?",
    "How do I charge my phone faster?", "How does the internet work?",
    "Explain how a car engine works in detail.", "What is machine learning?",
]
