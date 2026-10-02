@echo off
REM Usage: ncert main.py ask "What is biodiversity?" --cls 6 --index index_lsa --llm extractive
docker compose run --rm ncert python %*
