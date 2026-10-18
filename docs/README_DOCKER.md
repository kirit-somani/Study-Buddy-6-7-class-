# Running the NCERT Science RAG with Docker (Windows, Mac, Linux)

Everyone on the team runs the **same environment**, so results (chunks, indexes, metrics) match across machines.
You do not need to install Python.

## One-time setup (Windows)

1. Install **Docker Desktop** (docker.com/products/docker-desktop). Keep "Use WSL 2" ticked, then restart.
2. Open Docker Desktop once and wait until it says "Engine running".
3. Get the project folder (unzip, or `git clone`). Open **PowerShell** inside it
   (File Explorer -> click the address bar -> type `powershell` -> Enter).
4. Check Docker works, then build the image (first time only, about 5-10 minutes, about 2 GB):

```powershell
docker --version
docker compose build
```

## Everyday commands

Use the wrapper `ncert` (it runs `docker compose run --rm ncert python ...`). In PowerShell write `.\ncert.bat`,
in cmd write `ncert.bat`, on Mac/Linux write `./ncert.sh`. Examples below use PowerShell.

| Task | Command |
|---|---|
| Run Web App + API | `docker compose up --build` |
| Run Background Daemon | `docker compose up -d` |
| Stop Container | `docker compose down` |
| View Logs | `docker compose logs -f` |
| Run Automated Pytests | `docker compose run --rm ncert pytest backend/tests -v` |
| Download NCERT PDFs | `docker compose run --rm ncert python backend/download_data.py` |
| Build from-scratch LSA index | `docker compose run --rm ncert python backend/main.py build --embedder lsa --index index_lsa` |
| Build pretrained ST index | `docker compose run --rm ncert python backend/main.py build --embedder st --index index_st` |
| Check text chunk quality | `docker compose run --rm ncert python backend/inspect_chunks.py --index index_lsa --samples 5` |
| CLI Ask a question | `docker compose run --rm ncert python backend/main.py ask "What is photosynthesis?" --cls 7 --index index_lsa` |
| Open an interactive shell | `docker compose run --rm ncert bash` |

The `main.py build --embedder st` command downloads the embedding model the first time. It is stored in the Docker volume (`hf_cache`) and reused afterwards without re-downloading.

## Where files live

The project folder on your computer is mounted into the container, so everything is a normal file on your machine:

- `data/` NCERT PDFs (not committed to git; each person runs `download_data.py`)
- `index_lsa/`, `index_st/` built indexes (not committed; rebuild with the commands above)
- `benchmark/benchmark.jsonl` the shared question set (**committed**; this is the team's dataset)
- `results/` evaluation CSVs

Editing a `.py` file on your machine takes effect immediately. Rebuild the image only when `requirements.txt` changes:
`docker compose build`.

## Working as a team on the benchmark

- Everyone builds indexes in Docker, so chunking is identical. Benchmark answers are labelled by
  **class / chapter / page**, so they stay valid even if an index is rebuilt.
- To split the review: one person generates the drafts and commits `benchmark/benchmark.jsonl`.
  Split it into parts (one per person), each person reviews their own part, then the parts are joined again.
  Do not have two people edit the same file at once; the last save wins.
- Questions you write by hand (`benchmark.py add`) are marked `"rule": "manual"` so results can be reported separately.

## Troubleshooting

| Problem | Fix |
|---|---|
| `docker: command not found` | Docker Desktop is not installed or not running. Start it and reopen PowerShell |
| `error during connect ... pipe` | Docker Desktop is still starting. Wait for "Engine running" |
| Build fails while installing torch | Retry `docker compose build`. If it keeps failing, send the last 20 lines of the output |
| Very slow file access | Keep the project on the WSL filesystem (`\\wsl$\Ubuntu\home\you\ncert_rag`) instead of `C:\Users\...` |
| `ncert.bat is not recognized` | In PowerShell use `.\ncert.bat` (with the leading `.\`) |
| Embedding model download hangs | Check your internet connection and rerun; the model is cached after the first success |
| Interactive review shows odd input | Run it from PowerShell or Windows Terminal, not from an IDE's output panel |
