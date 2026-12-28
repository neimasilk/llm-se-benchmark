# Isolated execution environment for the replication study.
# Build context must contain ./zrb = `git archive HEAD src pyproject.toml README.md`
# (src/ is byte-identical to 5ad00821, the revision that produced the original 55 runs).
FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends curl procps && rm -rf /var/lib/apt/lists/*
COPY zrb /opt/zrb
RUN pip install --no-cache-dir /opt/zrb fastapi uvicorn requests httpx pytest
RUN useradd -m agent
USER agent
WORKDIR /home/agent
