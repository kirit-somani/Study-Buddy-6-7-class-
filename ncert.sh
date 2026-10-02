#!/usr/bin/env sh
# Usage: ./ncert.sh main.py ask "What is biodiversity?" --cls 6 --index index_lsa --llm extractive
exec docker compose run --rm ncert python "$@"
