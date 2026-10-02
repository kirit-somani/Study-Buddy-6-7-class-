"""
Run the retrieval benchmark and compare strategies.

  python eval_retrieval.py                          # dense vs bm25 vs hybrid on verified questions
  python eval_retrieval.py --grade-filter           # simulate student selecting Grade 6/7
  python eval_retrieval.py --include-unverified     # quick test before you finish reviewing
  python eval_retrieval.py --indexes index_lsa index_st --modes hybrid  # compare embedders
  python eval_retrieval.py --reranker               # add from-scratch reranker step
  python eval_retrieval.py --query-expand           # enable query expansion

Prints overall and per-question-type tables, and writes results/retrieval_results.csv.
"""
import argparse
import csv
import os
import time
from collections import defaultdict

from benchmark import BENCH_PATH, load_jsonl
from metrics import average, score_query
from rag import RAG

KS = (1, 3, 5, 10)
COLS = ["mrr", "hit@1", "hit@3", "hit@5", "recall@5", "recall@10", "ndcg@5", "ndcg@10"]


def evaluate(rag, items, mode, grade_filter, reranker=None):
    rows, by_type, lat = [], defaultdict(list), []
    for it in items:
        t0 = time.perf_counter()
        hits = rag.retrieve(it["question"], k=max(KS),
                            cls=it["grade"] if grade_filter else None, mode=mode)
        if reranker is not None:
            hits = reranker.rerank(it["question"], hits, top_k=max(KS))
        lat.append(time.perf_counter() - t0)
        s = score_query(hits, it["gold"], KS)
        rows.append(s)
        by_type[it["type"]].append(s)
    overall = average(rows)
    overall["latency_ms"] = 1000 * sum(lat) / len(lat)
    return overall, {t: average(r) for t, r in by_type.items()}, {t: len(r) for t, r in by_type.items()}


def print_table(title, table, cols):
    print(f"\n{title}")
    print(f'{"":28s}' + "".join(f"{c:>11s}" for c in cols))
    for name, row in table.items():
        print(f"{name:28s}" + "".join(f"{row.get(c, 0):11.3f}" for c in cols))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modes", nargs="+", default=["dense", "bm25", "hybrid"])
    ap.add_argument("--indexes", nargs="+", default=["index_lsa"],
                    help="one or more index folders, e.g. index_lsa index_st index_section")
    ap.add_argument("--grade-filter", action="store_true")
    ap.add_argument("--include-unverified", action="store_true")
    ap.add_argument("--reranker", action="store_true",
                    help="Apply from-scratch reranker after retrieval")
    ap.add_argument("--query-expand", action="store_true",
                    help="Use query expansion before retrieval")
    ap.add_argument("--types", nargs="+", default=None,
                    help="Evaluate only these question types e.g. direct why_how")
    a = ap.parse_args()

    items = [i for i in load_jsonl(BENCH_PATH)
             if i["answerable"] and not i.get("rejected") and (i["verified"] or a.include_unverified)]
    if a.types:
        items = [i for i in items if i.get("type") in a.types]
    if not items:
        raise SystemExit("No benchmark items. Run benchmark.py generate + review first.")
    print(f"{len(items)} answerable questions | grade filter: {a.grade_filter} | reranker: {a.reranker}")

    overall, per_type, configs = {}, {}, []
    counts = {}
    for idx in a.indexes:
        rag = RAG(idx)
        rag.load()

        rr = None
        if a.reranker:
            from reranker import Reranker
            rr = Reranker(rag.chunks, rag.embedder)

        qp = None
        if a.query_expand:
            from query_proc import QueryProcessor
            qp = QueryProcessor(rag.chunks, rag.embedder)

        for mode in a.modes:
            suffix = ("" + ("+rr" if a.reranker else "") + ("+qe" if a.query_expand else ""))
            name = f"{idx}/{mode}{suffix}" if len(a.indexes) > 1 else f"{mode}{suffix}"

            eval_items = items
            if qp is not None:
                eval_items = []
                for it in items:
                    _, expanded = qp.process(it["question"])
                    eval_items.append({**it, "question": expanded[0]})

            o, bt, c = evaluate(rag, eval_items, mode, a.grade_filter, reranker=rr)
            overall[name], per_type[name] = o, bt
            counts = c
            configs.append(name)

    print_table("OVERALL", overall, COLS + ["latency_ms"])
    for t in sorted(counts):
        print_table(f"TYPE: {t} (n={counts[t]})", {m: per_type[m].get(t, {}) for m in configs}, COLS)

    os.makedirs("results", exist_ok=True)
    with open("results/retrieval_results.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["mode", "question_type"] + COLS)
        for m in configs:
            w.writerow([m, "ALL"] + [round(overall[m].get(c, 0), 4) for c in COLS])
            for t, row in per_type[m].items():
                w.writerow([m, t] + [round(row.get(c, 0), 4) for c in COLS])
    print("\nSaved results/retrieval_results.csv")


if __name__ == "__main__":
    main()
