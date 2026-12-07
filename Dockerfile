# One image definition, three targets: app, indexer, evals.
FROM python:3.12-slim AS base
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    EMBED_CACHE=/models SHOPBOT_ROOT=/lab PYTHONPATH=/lab/app:/lab
WORKDIR /lab
COPY app/requirements.txt app/requirements.txt
RUN pip install -r app/requirements.txt
# Bake the embedding model into the image so nothing downloads at runtime.
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5', cache_dir='/models')"
COPY app/ app/
COPY corpus/ corpus/
COPY data/ data/
COPY indexer/ indexer/

FROM base AS app
EXPOSE 8000
CMD ["uvicorn", "shopbot.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload", "--reload-dir", "/lab/app"]

FROM base AS indexer
CMD ["python", "-m", "indexer.index"]

FROM base AS evals
COPY --from=node:22-bookworm-slim /usr/local/bin/node /usr/local/bin/node
COPY --from=node:22-bookworm-slim /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && ln -s /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
 && npm install -g promptfoo@0.126.0 --no-fund --no-audit --loglevel=error
COPY evals/requirements.txt evals/requirements.txt
RUN pip install -r evals/requirements.txt
COPY evals/ evals/
ENTRYPOINT ["python", "-m", "evals.run"]
CMD ["all"]
