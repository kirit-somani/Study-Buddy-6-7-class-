import argparse
import json
import os
import random
import re
from collections import Counter

BENCH_PATH = "benchmark/benchmark.jsonl"
_CANDIDATE_PATHS = ["index_lsa/chunks.json", "index_st/chunks.json", "index/chunks.json"]
CHUNKS_PATH = next((p for p in _CANDIDATE_PATHS if __import__("os").path.exists(p)), "index_lsa/chunks.json")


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


def cmd_generate_rules(a):
    from qgen import generate_questions
    with open(CHUNKS_PATH, encoding="utf-8") as f:
        chunks = json.load(f)
    items = load_jsonl(BENCH_PATH)
    have = {i["question"] for i in items}
    drafts = [d for d in generate_questions(chunks, a.n, a.seed, a.max_df) if d["question"] not in have]
    for d in drafts:
        d["id"] = next_id(items)
        items.append(d)
    save_jsonl(BENCH_PATH, items)
    print(f"Done. {len(drafts)} new drafts -> {BENCH_PATH}. Now run: python benchmark.py review")
    if len(drafts) < a.n:
        print(f"(Only {len(drafts)} of {a.n} possible. Raise --max-df, or add more with: python benchmark.py add)")


def cmd_generate(a):
    return cmd_generate_rules(a)



def cmd_generate_oos(a):
    items = load_jsonl(BENCH_PATH)
    from qgen import OOS_QUESTIONS
    have = {i["question"] for i in items}
    pool = [q for q in OOS_QUESTIONS if q not in have]
    random.Random(42).shuffle(pool)
    for q in pool[:a.n]:
        items.append({"id": next_id(items), "question": q, "type": "out_of_scope", "grade": "", "chapter": "",
                      "difficulty": "n/a", "expected_answer": "", "gold": [], "answerable": False,
                      "verified": False, "rule": "oos_list"})
    save_jsonl(BENCH_PATH, items)
    print(f"Added {min(a.n, len(pool))} out-of-scope drafts from the built-in list ({len(pool)} were available).")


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


def cmd_add(a):
    """Interactively add hand-written questions (best way to get application / paraphrased questions)."""
    items = load_jsonl(BENCH_PATH)
    known = set()
    if os.path.exists(CHUNKS_PATH):
        with open(CHUNKS_PATH, encoding="utf-8") as f:
            known = {(c["class"], c["chapter"], c["page"]) for c in json.load(f)}
    types = ["application", "direct", "why_how", "comparison", "multi_concept"]
    print("Add questions you wrote yourself. Leave the question empty to finish.")
    print("Tip: use everyday wording that does NOT copy the textbook, e.g. 'Why does a steel spoon get hot in tea?'")
    while True:
        try:
            q = input("\nQuestion: ").strip()
            if not q:
                break
            t = input(f"Type {types} [application]: ").strip() or "application"
            grade = input("Grade (6/7): ").strip()
            ans = input("Expected answer (1-3 sentences): ").strip()
            src = input("Source pages as 'chapter page', comma separated (e.g. ch06 5, ch06 6): ").strip()
            gold = []
            for part in src.split(","):
                ch, pg = part.split()
                gold.append({"class": grade, "chapter": ch, "page": int(pg)})
            for g in gold:
                if known and (g["class"], g["chapter"], g["page"]) not in known:
                    print(f"  warning: Class {g['class']} {g['chapter']} p.{g['page']} has no chunk in the index")
            items.append({"id": next_id(items), "question": q, "type": t if t in types else "application",
                          "grade": grade, "chapter": gold[0]["chapter"], "difficulty": "medium",
                          "expected_answer": ans, "gold": gold, "answerable": True, "verified": True,
                          "rule": "manual"})
            save_jsonl(BENCH_PATH, items)
            print("  saved.")
        except (KeyboardInterrupt, EOFError):
            break
        except ValueError:
            print("  could not read the source pages, try again (format: ch06 5, ch06 6)")


def cmd_stats(a):
    items = load_jsonl(BENCH_PATH)
    ok = [i for i in items if i["verified"]]
    print(f"total drafts: {len(items)} | verified: {len(ok)} | rejected: {sum(bool(i.get('rejected')) for i in items)}")
    for title, key in [("by type", "type"), ("by grade", "grade"), ("by difficulty", "difficulty"), ("by source rule", "rule")]:
        print(f"\n{title} (verified):")
        for k, v in sorted(Counter(i.get(key, 'llm') for i in ok).items()):
            print(f"  {k or '-':15s} {v}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate")
    g.add_argument("--n", type=int, default=400)
    g.add_argument("--seed", type=int, default=42)
    g.add_argument("--max-df", type=float, default=0.35)
    o = sub.add_parser("generate-oos")
    o.add_argument("--n", type=int, default=45)
    sub.add_parser("review"); sub.add_parser("stats"); sub.add_parser("add")
    a = ap.parse_args()
    {"generate": cmd_generate, "generate-oos": cmd_generate_oos, "review": cmd_review, "stats": cmd_stats, "add": cmd_add}[a.cmd](a)
