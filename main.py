"""
Usage:
  python main.py build                       # read PDFs in data/ and build the index
  python main.py build --data data_test --index index_test   # small test run
  python main.py ask "What is photosynthesis?" --cls 7
  python main.py chat --cls 6 --llm ollama   # interactive loop

From-scratch pipeline (no pretrained models, no LLM):
  python main.py build --embedder lsa --index index_lsa
  python main.py ask "Why do plants need sunlight?" --cls 6 --index index_lsa --llm extractive
"""
import argparse

from rag import RAG


def show(answer, hits):
    print("\n" + answer)
    if "could not find" in answer.lower():
        return
    print("\nSources retrieved:")
    seen = set()
    for h in hits:
        key = (h["class"], h["chapter"], h["page"])
        if key not in seen:
            seen.add(key)
            print(f'  - Class {h["class"]} | {h["chapter"]} | p.{h["page"]}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "ask", "chat"])
    ap.add_argument("question", nargs="?")
    ap.add_argument("--cls", choices=["6", "7"])
    ap.add_argument("--chapter")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--llm", choices=["claude", "ollama", "extractive"], default="claude")
    ap.add_argument("--embedder", choices=["st", "lsa"], default="st", help="for build: pretrained (st) or from-scratch (lsa)")
    ap.add_argument("--dims", type=int, default=150, help="LSA dimensions")
    ap.add_argument("--min-coverage", type=float, default=0.45, help="extractive: decline below this match confidence")
    ap.add_argument("--data", default="data", help="folder containing class6/ class7/ PDFs")
    ap.add_argument("--index", default="index", help="folder where the index is saved/loaded")
    a = ap.parse_args()

    rag = RAG(a.index)
    if a.cmd == "build":
        rag.build(a.data, a.embedder, a.dims)
        return

    rag.load()
    if a.cmd == "ask":
        ans, hits = rag.ask(a.question, a.k, a.cls, a.chapter, a.llm, a.min_coverage)
        show(ans, hits)
    else:
        while True:
            q = input("\nQuestion (or 'exit'): ").strip()
            if q.lower() in {"exit", "quit", ""}:
                break
            ans, hits = rag.ask(q, a.k, a.cls, a.chapter, a.llm, a.min_coverage)
            show(ans, hits)


if __name__ == "__main__":
    main()
