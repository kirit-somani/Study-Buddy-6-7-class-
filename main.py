"""
Usage:
  python main.py build                       # read PDFs in data/ and build the index
  python main.py ask "What is photosynthesis?" --cls 7
  python main.py chat --cls 6 --llm ollama   # interactive loop
"""
import argparse

from rag import RAG


def show(answer, hits):
    print("\n" + answer)
    print("\nSources:")
    for h in hits:
        print(f'  - Class {h["class"]} | {h["chapter"]} | p.{h["page"]}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "ask", "chat"])
    ap.add_argument("question", nargs="?")
    ap.add_argument("--cls", choices=["6", "7"])
    ap.add_argument("--chapter")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--llm", choices=["claude", "ollama"], default="claude")
    a = ap.parse_args()

    rag = RAG()
    if a.cmd == "build":
        rag.build("data")
        return

    rag.load()
    if a.cmd == "ask":
        ans, hits = rag.ask(a.question, a.k, a.cls, a.chapter, a.llm)
        show(ans, hits)
    else:
        while True:
            q = input("\nQuestion (or 'exit'): ").strip()
            if q.lower() in {"exit", "quit", ""}:
                break
            ans, hits = rag.ask(q, a.k, a.cls, a.chapter, a.llm)
            show(ans, hits)


if __name__ == "__main__":
    main()
