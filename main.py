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
    ap.add_argument("--embedder", choices=["st", "lsa"], default="st")
    ap.add_argument("--dims", type=int, default=150, help="LSA dimensions")
    ap.add_argument("--min-coverage", type=float, default=0.45)
    ap.add_argument("--data", default="data")
    ap.add_argument("--index", default="index_lsa")
    a = ap.parse_args()

    rag = RAG(a.index)
    if a.cmd == "build":
        rag.build(a.data, a.embedder, a.dims)
        return

    rag.load()
    if a.cmd == "ask":
        ans, hits = rag.ask(a.question, a.k, a.cls, a.chapter, a.min_coverage)
        show(ans, hits)
    else:
        while True:
            q = input("\nQuestion (or 'exit'): ").strip()
            if q.lower() in {"exit", "quit", ""}:
                break
            ans, hits = rag.ask(q, a.k, a.cls, a.chapter, a.min_coverage)
            show(ans, hits)


if __name__ == "__main__":
    main()
