"""
Calibrate the abstention (out-of-scope) threshold from the benchmark.

Usage:
    python calibrate_oos.py                       # use index_lsa by default
    python calibrate_oos.py --index index_st --mode hybrid
    python calibrate_oos.py --plot                # also save a PR-curve PNG

What it does:
  1. Loads verified benchmark items (answerable + OOS).
  2. Computes the ExtractiveAnswerer coverage score for every item at k=5.
  3. Sweeps thresholds from 0.0 to 1.0 in steps of 0.01 and computes
       - Precision = TP / (TP + FP) on OOS items (correctly declined / total declined)
       - Recall    = TP / (TP + FN) on OOS items (correctly declined / total OOS)
       - F1 score  = 2 * P * R / (P + R)
       - Answerable recall  = fraction of answerable items NOT declined (we don't want to block real Qs)
  4. Reports the threshold that maximises F1 and saves it to config.json.

No LLM, no API, no external dependencies beyond numpy.
"""
import argparse
import json
import math
import os
from collections import Counter

import numpy as np

from benchmark import BENCH_PATH, load_jsonl
from extractive import ExtractiveAnswerer
from rag import RAG
from textproc import analyze


def load_rag_and_answerer(index_dir, mode, k):
    rag = RAG(index_dir)
    rag.load()
    ans = ExtractiveAnswerer(rag.chunks, rag.embedder, min_coverage=0.0)  # threshold applied externally
    return rag, ans


def collect_scores(rag, answerer, items, mode, k):
    """Return list of (coverage_score, is_oos) for each item."""
    results = []
    for i, it in enumerate(items):
        hits = rag.retrieve(it["question"], k=k, cls=it.get("grade") or None, mode=mode)
        cov = answerer.coverage(it["question"], hits, top=k)
        is_oos = not it["answerable"]
        results.append({"coverage": cov, "is_oos": is_oos, "question": it["question"],
                         "type": it.get("type", "?"), "id": it.get("id", "?")})
        if (i + 1) % 50 == 0:
            print(f"  {i + 1}/{len(items)} scored...")
    return results


def sweep(results, steps=200):
    """Sweep threshold and compute P, R, F1, answerable-recall at each step."""
    scores = [r["coverage"] for r in results]
    lo, hi = min(scores), max(scores)
    thresholds = np.linspace(lo, hi, steps + 1)

    rows = []
    n_oos = sum(1 for r in results if r["is_oos"])
    n_ans = len(results) - n_oos

    for thr in thresholds:
        # OOS = declined (score < threshold); answerable = accepted (score >= threshold)
        tp = sum(1 for r in results if r["is_oos"] and r["coverage"] < thr)   # correctly declined OOS
        fp = sum(1 for r in results if not r["is_oos"] and r["coverage"] < thr)  # answerable wrongly declined
        fn = sum(1 for r in results if r["is_oos"] and r["coverage"] >= thr)   # OOS wrongly answered
        prec = tp / (tp + fp) if (tp + fp) > 0 else 1.0
        rec  = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1   = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0
        ans_recall = (n_ans - fp) / n_ans if n_ans > 0 else 1.0
        rows.append({"threshold": float(thr), "precision": prec, "recall": rec,
                      "f1": f1, "answerable_recall": ans_recall,
                      "tp": tp, "fp": fp, "fn": fn})
    return rows


def find_best(rows, min_ans_recall=0.85):
    """Best F1 among rows where answerable_recall >= min_ans_recall."""
    candidates = [r for r in rows if r["answerable_recall"] >= min_ans_recall]
    if not candidates:
        candidates = rows  # relax constraint if no valid threshold found
    return max(candidates, key=lambda r: r["f1"])


def save_config(threshold, config_path="config.json"):
    cfg = {}
    if os.path.exists(config_path):
        with open(config_path) as f:
            cfg = json.load(f)
    cfg["min_coverage"] = round(threshold, 4)
    with open(config_path, "w") as f:
        json.dump(cfg, f, indent=2)
    print(f"Saved min_coverage={cfg['min_coverage']} to {config_path}")


def plot_pr_curve(rows, out_path="results/oos_pr_curve.txt"):
    """ASCII-art PR curve, no matplotlib required."""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    W, H = 60, 20
    canvas = [[" "] * W for _ in range(H)]
    for r in rows:
        x = int(r["recall"] * (W - 1))
        y = int((1 - r["precision"]) * (H - 1))
        canvas[max(0, min(H - 1, y))][max(0, min(W - 1, x))] = "."
    lines = ["OOS Precision-Recall curve (. = one threshold)", "P"]
    for row in canvas:
        lines.append("|" + "".join(row))
    lines.append("+" + "-" * W + ">R")
    with open(out_path, "w") as f:
        f.write("\n".join(lines))
    print(f"ASCII PR curve saved to {out_path}")


def print_distribution(results):
    scores_oos = [r["coverage"] for r in results if r["is_oos"]]
    scores_ans = [r["coverage"] for r in results if not r["is_oos"]]
    def hist(scores, n_bins=10):
        lo, hi = min(scores), max(scores)
        bins = [0] * n_bins
        for s in scores:
            b = min(n_bins - 1, int((s - lo) / (hi - lo + 1e-9) * n_bins))
            bins[b] += 1
        return lo, hi, bins
    print("\n=== Coverage score distributions ===")
    for label, scores in [("OOS (should be low)", scores_oos), ("Answerable (should be high)", scores_ans)]:
        if not scores:
            continue
        lo, hi, bins = hist(scores)
        print(f"\n  {label}  (n={len(scores)}, min={lo:.3f}, max={hi:.3f}, mean={sum(scores)/len(scores):.3f})")
        for i, b in enumerate(bins):
            thr = lo + (hi - lo) * i / len(bins)
            print(f"    [{thr:.2f}] {'█' * b}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", default="index_lsa")
    ap.add_argument("--mode",  default="hybrid", choices=["dense", "bm25", "hybrid"])
    ap.add_argument("--k",     type=int, default=5)
    ap.add_argument("--min-ans-recall", type=float, default=0.85,
                    help="Minimum fraction of answerable questions that must NOT be declined")
    ap.add_argument("--plot", action="store_true", help="Save ASCII PR curve")
    ap.add_argument("--config", default="config.json")
    a = ap.parse_args()

    items = [i for i in load_jsonl(BENCH_PATH)
             if i["verified"] and not i.get("rejected")]
    if not items:
        raise SystemExit("No verified benchmark items. Run: python benchmark.py generate --llm rules "
                         "&& python benchmark.py review")

    n_ans = sum(1 for i in items if i["answerable"])
    n_oos = sum(1 for i in items if not i["answerable"])
    print(f"Loaded {len(items)} verified items: {n_ans} answerable, {n_oos} OOS")
    if n_oos == 0:
        raise SystemExit("No OOS items in benchmark. Add with: python benchmark.py generate-oos --llm rules")

    print(f"Loading index from '{a.index}' ...")
    rag, answerer = load_rag_and_answerer(a.index, a.mode, a.k)

    print(f"Scoring {len(items)} questions (mode={a.mode}, k={a.k}) ...")
    results = collect_scores(rag, answerer, items, a.mode, a.k)
    print_distribution(results)

    print("\n=== Threshold sweep ===")
    rows = sweep(results, steps=200)
    best = find_best(rows, a.min_ans_recall)

    print(f"\n{'Threshold':>10} {'Precision':>10} {'Recall':>10} {'F1':>10} {'AnsRecall':>10}")
    for r in rows[::10]:  # print every 10th
        marker = " <-- BEST" if abs(r["threshold"] - best["threshold"]) < 1e-9 else ""
        print(f"{r['threshold']:10.3f} {r['precision']:10.3f} {r['recall']:10.3f} "
              f"{r['f1']:10.3f} {r['answerable_recall']:10.3f}{marker}")

    print(f"\n{'':=<60}")
    print(f"Best threshold : {best['threshold']:.4f}")
    print(f"OOS precision  : {best['precision']:.3f}  (of declined items, how many are truly OOS)")
    print(f"OOS recall     : {best['recall']:.3f}  (of OOS items, how many were declined)")
    print(f"F1             : {best['f1']:.3f}")
    print(f"Answerable kept: {best['answerable_recall']:.3f}  (real questions not blocked)")
    print(f"TP={best['tp']}  FP={best['fp']}  FN={best['fn']}")

    if a.plot:
        plot_pr_curve(rows)

    save_config(best["threshold"], a.config)

    # Save full sweep CSV
    os.makedirs("results", exist_ok=True)
    import csv
    with open("results/oos_calibration.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    print("Saved results/oos_calibration.csv")

    # Per-item failures at best threshold
    thr = best["threshold"]
    wrong = [r for r in results if (r["is_oos"] and r["coverage"] >= thr)
                                 or (not r["is_oos"] and r["coverage"] < thr)]
    if wrong:
        print(f"\nMis-classified at threshold={thr:.4f} ({len(wrong)} items):")
        for r in wrong[:15]:
            label = "OOS→answered" if r["is_oos"] else "ANS→declined"
            print(f"  [{label}] cov={r['coverage']:.3f} | {r['question'][:80]}")


if __name__ == "__main__":
    main()
