"""
Check the quality of extracted chunks BEFORE building the benchmark.

  python inspect_chunks.py                       # inspects index/chunks.json
  python inspect_chunks.py --index index_test    # inspect the small test index
  python inspect_chunks.py --samples 5

Reports: chunk counts, size stats, repeated headers/footers, likely-garbled chunks, random samples.
"""
import argparse
import json
import os
import random
import re
from collections import Counter


def words(t):
    return re.findall(r"\S+", t)


def garble_score(t):
    """Heuristics for broken extraction."""
    w = words(t)
    if not w:
        return 1.0
    single = sum(1 for x in w if len(x) == 1 and x.isalpha() and x.lower() not in "ai") / len(w)
    weird = sum(1 for ch in t if not (ch.isalnum() or ch.isspace() or ch in ".,;:!?()'\"-%/°+=&|")) / len(t)
    return max(single, weird * 3) + (1.0 if "\ufffd" in t else 0.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", default="index")
    ap.add_argument("--samples", type=int, default=3)
    a = ap.parse_args()

    path = os.path.join(a.index, "chunks.json")
    if not os.path.exists(path):
        raise SystemExit(f"{path} not found. Run: python main.py build")
    with open(path, encoding="utf-8") as f:
        chunks = json.load(f)
    n = len(chunks)
    print(f"Total chunks: {n}")

    # --- size stats
    sizes = [len(words(c["text"])) for c in chunks]
    print(f"Words per chunk: min {min(sizes)} | avg {sum(sizes) / n:.0f} | max {max(sizes)}")
    tiny = sum(1 for s in sizes if s < 30)
    print(f"Very short chunks (<30 words): {tiny} ({100 * tiny / n:.1f}%)")

    # --- per chapter
    per = Counter((c["class"], c["chapter"]) for c in chunks)
    print("\nChunks per chapter:")
    for (cls, ch), v in sorted(per.items()):
        print(f"  Class {cls} {ch}: {v}")

    # --- repeated phrases (headers / footers show up in many chunks)
    freq = Counter()
    for c in chunks:
        w = [x.lower() for x in words(c["text"])]
        freq.update({" ".join(w[i:i + 5]) for i in range(len(w) - 4)})
    rep = [(p, v) for p, v in freq.most_common(40) if v >= max(5, 0.05 * n)]
    print("\nPhrases repeated in >=5% of chunks (likely headers/footers to clean):")
    if rep:
        for p, v in rep[:10]:
            print(f"  {v:4d}x  '{p}'")
        print("  -> add a pattern to HEADER_PATTERNS in rag.py to remove these.")
    else:
        print("  none found (good)")

    # --- garbled chunks
    bad = sorted(((garble_score(c["text"]), c) for c in chunks), key=lambda x: -x[0])
    bad = [(s, c) for s, c in bad if s > 0.25]
    print(f"\nPossibly garbled chunks: {len(bad)}")
    for s, c in bad[:3]:
        print(f"  [{s:.2f}] Class {c['class']} {c['chapter']} p.{c['page']}: {c['text'][:150]}...")

    # --- random samples
    random.seed(1)
    print("\n" + "=" * 70 + "\nRANDOM SAMPLES (read these yourself!)")
    for c in random.sample(chunks, min(a.samples, n)):
        print(f"\n--- Class {c['class']} | {c['chapter']} | p.{c['page']} ---\n{c['text']}")


if __name__ == "__main__":
    main()
