FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HF_HOME=/cache/huggingface

# wamerican provides /usr/share/dict/words, which the text-repair step in rag.py uses
# (it fixes glued words like "ourown"). Without it the repair falls back to a weaker mode.
RUN apt-get update \
    && apt-get install -y --no-install-recommends wamerican \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# CPU-only PyTorch first: avoids downloading the multi-GB CUDA build.
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Code is copied so the image works on its own. docker-compose.yml also bind-mounts the project
# folder over /app, so edits on your machine take effect without rebuilding.
COPY . .

CMD ["python", "main.py", "--help"]
