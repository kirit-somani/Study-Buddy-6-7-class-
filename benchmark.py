"""
Benchmark builder for the NCERT Science RAG.

Workflow (LLM drafts, humans verify):
  python benchmark.py generate --n 400            # draft answerable questions from indexed chunks
  python benchmark.py generate-oos --n 40         # draft out-of-scope questions
  python benchmark.py review                      # accept / edit / reject each draft in the terminal
  python benchmark.py stats                       # counts by type / grade / verified

Item schema (one JSON object per line in benchmark/benchmark.jsonl):
{
  "id": "q0001", "question": "...", "type": "direct|why_how|comparison|application|multi_concept|out_of_scope",
  "grade": "6", "chapter": "ch03", "difficulty": "easy|medium|hard",
  "expected_answer": "...", "gold": [{"class": "6", "chapter": "ch03", "page": 4}, ...],
  "answerable": true, "verified": false
}
Requires `python main.py build` first (uses index/chunks.json) and ANTHROPIC_API_KEY.
"""
import argparse
import json
import os
import random
import re
from collections import Counter

BENCH_PATH = "benchmark/benchmark.jsonl"
CHUNKS_PATH = "index/chunks.json"
MODEL = "claude-sonnet-5-5"

# target mix of question types (multi_concept uses 2 chunks)
TYPE_WEIGHTS = {"direct": 0.20, "why_how": 0.25, "comparison": 0.10,
                "application": 0.20, "multi_concept": 0.25}

TYPE_HINTS = {
    "direct": "a direct factual or definition question (What is...? Name the...)",
    "why_how": "a 'why' or 'how' question that asks for an explanation",
    "comparison": "a question asking to compare or differentiate two things",
    "application": "an everyday-life application question (e.g. 'Why does a metal spoon get hot in hot tea?') "
                   "whose answer is NOT a copied sentence but follows from the passage",
    "multi_concept": "a question whose answer needs information from BOTH passages combined",
}


# ----------------------------------------------------------------------------
def load_jsonl(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def save_jsonl(path, items):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")


def llm_json(prompt, max_tokens=1200):
    import anthropic
    r = anthropic.Anthropic().messages.create(
        model=MODEL, max_tokens=max_tokens,
        messages=[{"role": "user", "content": prompt}],
    )
    text = re.sub(r"^```(?:json)?|```$", "", r.content[0].text.strip(), flags=re.M).strip()
    return json.loads(text)


def next_id(items):
    n = max([int(i["id"][1:]) for i in items if i["id"][1:].isdigit()] + [0])
    return f"q{n + 1:04d}"


def gold_of(chunks):
    seen, out = set(), []
    for c in chunks:
        key = (c["class"], c["chapter"], c["page"])
        if key not in seen:
            seen.add(key)
            out.append({"class": c["class"], "chapter": c["chapter"], "page": c["page"]})
    return out


# ----------------------------------------------------------------------------
def gen_prompt(qtype, passages, grade):
    ctx = "\n\n".join(f"[Passage {i + 1}]\n{p['text']}" for i, p in enumerate(passages))
    return f"""You are helping build a test set for a Grade {grade} CBSE/NCERT Science tutor.

Using ONLY the passage(s) below, write ONE question of this kind: {TYPE_HINTS[qtype]}.

Rules:
- Write like a real Grade {grade} student would ask. Do NOT copy phrases from the passage; paraphrase.
- The question must be answerable from the passage(s) alone, without outside knowledge.
- Give a short expected answer (1-3 sentences) a Grade {grade} student would understand.
- Rate difficulty: easy, medium or hard.
- If a good question of this kind is impossible from this text, return {{"skip": true}}.

Return ONLY JSON: {{"question": "...", "expected_answer": "...", "difficulty": "easy|medium|hard"}}

{ctx}"""


def cmd_generate(a):
    random.seed(a.seed)
    with open(CHUNKS_PATH, encoding="utf-8") as f:
        chunks = [c for c in json.load(f) if len(c["text"].split()) >= 60]
    by_chapter = {}
    for c in chunks:
        by_chapter.setdefault((c["class"], c["chapter"]), []).append(c)
    chapters = list(by_chapter)

    items = load_jsonl(BENCH_PATH)
    types = random.choices(list(TYPE_WEIGHTS), weights=TYPE_WEIGHTS.values(), k=a.n)
    made = 0
    for qtype in types:
        key = random.choice(chapters)  # even spread across chapters
        pool = by_chapter[key]
        need = 2 if qtype == "multi_concept" else 1
        if len(pool) < need:
            continue
        passages = random.sample(pool, need)
        if need == 2 and passages[0]["page"] == passages[1]["page"]:
            continue  # want evidence from different pages
        try:
            out = llm_json(gen_prompt(qtype, passages, key[0]))
        except Exception as e:
            print("skip (error):", e)
            continue
        if out.get("skip"):
            continue
        items.append({
            "id": next_id(items), "question": out["question"].strip(), "type": qtype,
            "grade": key[0], "chapter": key[1], "difficulty": out.get("difficulty", "medium"),
            "expected_answer": out["expected_answer"].strip(), "gold": gold_of(passages),
            "answerable": True, "verified": False,
        })
        made += 1
        if made % 10 == 0:
            save_jsonl(BENCH_PATH, items)
            print(f"{made} drafted...")
    save_jsonl(BENCH_PATH, items)
    print(f"Done. {made} new drafts -> {BENCH_PATH}. Now run: python benchmark.py review")


def cmd_generate_oos(a):
    items = load_jsonl(BENCH_PATH)
    prompt = """Write 15 questions that a Grade 6-7 student might ask a science tutor but that are
OUT OF SCOPE for the CBSE/NCERT Grade 6-7 Science textbooks. Mix these kinds:
- advanced science far beyond Grade 7 (e.g. quantum mechanics, organic reaction mechanisms)
- non-science topics (sports scores, movies, homework help in other subjects)
- questions needing real-time or personal information
Return ONLY a JSON list of strings."""
    made = 0
    while made < a.n:
        for q in llm_json(prompt):
            items.append({
                "id": next_id(items), "question": q.strip(), "type": "out_of_scope",
                "grade": "", "chapter": "", "difficulty": "n/a", "expected_answer": "",
                "gold": [], "answerable": False, "verified": False,
            })
            made += 1
    save_jsonl(BENCH_PATH, items)
    print(f"Added {made} out-of-scope drafts.")


# ----------------------------------------------------------------------------
def cmd_review(a):
    items = load_jsonl(BENCH_PATH)
    with open(CHUNKS_PATH, encoding="utf-8") as f:
        chunks = json.load(f)
    lookup = {}
    for c in chunks:
        lookup.setdefault((c["class"], c["chapter"], c["page"]), []).append(c["text"])

    todo = [i for i in items if not i["verified"] and not i.get("rejected")]
    print(f"{len(todo)} items to review.  [a]ccept  [e]dit question/answer  [r]eject  [s]kip  [q]uit\n")
    for it in todo:
        print("=" * 80)
        print(f'{it["id"]} | {it["type"]} | Class {it["grade"]} {it["chapter"]} | {it["difficulty"]}')
        print("Q:", it["question"])
        print("A:", it["expected_answer"] or "(out-of-scope: should be declined)")
        for g in it["gold"]:
            print(f'\n  -- source Class {g["class"]} {g["chapter"]} p.{g["page"]}:')
            for t in lookup.get((g["class"], g["chapter"], g["page"]), [])[:2]:
                print("  ", t[:400])
        while True:
            k = input("\n[a/e/r/s/q] > ").strip().lower()
            if k == "a":
                it["verified"] = True
                break
            if k == "e":
                q = input("New question (enter to keep): ").strip()
                ans = input("New answer   (enter to keep): ").strip()
                it["question"] = q or it["question"]
                it["expected_answer"] = ans or it["expected_answer"]
                it["verified"] = True
                break
            if k == "r":
                it["rejected"] = True
                break
            if k == "s":
                break
            if k == "q":
                save_jsonl(BENCH_PATH, items)
                return
        save_jsonl(BENCH_PATH, items)
    print("Review complete.")


def cmd_stats(a):
    items = load_jsonl(BENCH_PATH)
    ok = [i for i in items if i["verified"]]
    print(f"total drafts: {len(items)} | verified: {len(ok)} | rejected: {sum(bool(i.get('rejected')) for i in items)}")
    for title, key in [("by type", "type"), ("by grade", "grade"), ("by difficulty", "difficulty")]:
        print(f"\n{title} (verified):")
        for k, v in sorted(Counter(i[key] for i in ok).items()):
            print(f"  {k or '-':15s} {v}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate"); g.add_argument("--n", type=int, default=400); g.add_argument("--seed", type=int, default=42)
    o = sub.add_parser("generate-oos"); o.add_argument("--n", type=int, default=45)
    sub.add_parser("review"); sub.add_parser("stats")
    a = ap.parse_args()
    {"generate": cmd_generate, "generate-oos": cmd_generate_oos, "review": cmd_review, "stats": cmd_stats}[a.cmd](a)
