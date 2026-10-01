"""
Show the exact characters (with Unicode names) around a phrase in your index.
Use it to find hidden characters causing glitches like 'ourown'.

  python find_chars.py ourown
  python find_chars.py "heat it" --index index_test
  python find_chars.py --summary            # list all unusual characters in the index
"""
import argparse
import json
import os
import unicodedata
from collections import Counter

ap = argparse.ArgumentParser()
ap.add_argument("phrase", nargs="?")
ap.add_argument("--index", default="index_test")
ap.add_argument("--summary", action="store_true")
a = ap.parse_args()

with open(os.path.join(a.index, "chunks.json"), encoding="utf-8") as f:
    chunks = json.load(f)


def describe(ch):
    return f"U+{ord(ch):04X} {unicodedata.category(ch)} {unicodedata.name(ch, '?')}"


if a.summary or not a.phrase:
    c = Counter(ch for x in chunks for ch in x["text"]
                if not (ch.isascii() and (ch.isalnum() or ch in " .,;:!?'\"()-")))
    for ch, n in c.most_common(30):
        print(f"{ch!r:8} {describe(ch):60} x{n}")
else:
    shown = 0
    for x in chunks:
        i = x["text"].find(a.phrase)
        if i >= 0:
            seg = x["text"][max(0, i - 5): i + len(a.phrase) + 5]
            print(f"\nClass {x['class']} {x['chapter']} p.{x['page']}: {seg!r}")
            for ch in seg:
                if not (ch.isascii() and ch.isalnum()):
                    print(f"   {ch!r:8} {describe(ch)}")
            shown += 1
            if shown >= 3:
                break
    if not shown:
        print("phrase not found")
