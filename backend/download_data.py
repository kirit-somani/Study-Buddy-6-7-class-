"""
Download NCERT 'Curiosity' Science textbooks (Class 6 and Class 7) into data/class6 and data/class7.

  python download_data.py                # chapters only
  python download_data.py --prelims      # also download preface/contents PDFs

NCERT file naming:  https://ncert.nic.in/textbook/pdf/<book><NN>.pdf
  Class 6 book code: fecu1   -> fecu101.pdf ... fecu112.pdf  (12 chapters)
  Class 7 book code: gecu1   -> gecu101.pdf ... (12-13 chapters; script probes until files stop existing)
  Preface / contents: fecu1ps.pdf, gecu1ps.pdf

Files are saved as ch01.pdf, ch02.pdf ... so the RAG code can read class/chapter from the path.
Existing files are skipped, so the script is safe to re-run.
"""
import argparse
import os
import time

import requests

BASE = "https://ncert.nic.in/textbook/pdf/"
BOOKS = {"6": "fecu1", "7": "gecu1"}
MAX_CHAPTERS = 16  # upper bound to probe; stops after 2 consecutive missing chapters
HEADERS = {"User-Agent": "Mozilla/5.0 (educational project; NCERT PDF downloader)"}


def fetch(url, retries=3):
    """Return PDF bytes, or None if the file does not exist."""
    for attempt in range(retries):
        try:
            r = requests.get(url, headers=HEADERS, timeout=60)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            if not r.content.startswith(b"%PDF"):  # NCERT sometimes serves an HTML error page with 200
                return None
            return r.content
        except requests.RequestException as e:
            print(f"   retry {attempt + 1}/{retries} ({e})")
            time.sleep(2 * (attempt + 1))
    raise SystemExit(f"Could not download {url}. Check your internet/network settings, "
                     f"or download the file manually from ncert.nic.in/textbook.php")


def save(data, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prelims", action="store_true", help="also download preface/contents PDFs")
    ap.add_argument("--out", default="data")
    a = ap.parse_args()

    summary = {}
    for cls, code in BOOKS.items():
        folder = os.path.join(a.out, f"class{cls}")
        got, missing_in_row = 0, 0
        print(f"\n== Class {cls} ({code}) ==")
        for n in range(1, MAX_CHAPTERS + 1):
            dest = os.path.join(folder, f"ch{n:02d}.pdf")
            if os.path.exists(dest):
                print(f"  ch{n:02d} already exists, skipping")
                got += 1
                continue
            data = fetch(f"{BASE}{code}{n:02d}.pdf")
            if data is None:
                missing_in_row += 1
                if missing_in_row >= 2:
                    break
                continue
            missing_in_row = 0
            save(data, dest)
            got += 1
            print(f"  ch{n:02d} downloaded ({len(data) / 1024:.0f} KB)")
            time.sleep(1)  # be polite to the server
        if a.prelims:
            data = fetch(f"{BASE}{code}ps.pdf")
            if data:
                save(data, os.path.join(folder, "prelims.pdf"))
                print("  prelims downloaded")
        summary[cls] = got

    print("\nSummary:")
    for cls, n in summary.items():
        print(f"  Class {cls}: {n} chapter PDFs in {os.path.join(a.out, f'class{cls}')}")
    print("\nNext: python main.py build")
    print("Please check the chapter list against ncert.nic.in/textbook.php if a count looks wrong.")


if __name__ == "__main__":
    main()
