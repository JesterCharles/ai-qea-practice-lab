"""One-shot indexer: read corpus/, chunk, embed, write to Qdrant. Exits 0 when done.

    docker compose run --rm indexer        # re-index after changing chunking
"""

from __future__ import annotations

import sys
import time

from shopbot.config import settings
from shopbot.retrieval import index
from shopbot.retrieval.chunking import chunk_corpus
from shopbot.retrieval.corpus import load_corpus


def main() -> int:
    started = time.time()
    cfg = settings()
    docs = load_corpus(cfg.corpus_dir)
    if not docs:
        print(f"indexer: no documents found in {cfg.corpus_dir}", file=sys.stderr)
        return 1
    chunks = chunk_corpus(docs)
    written = index(chunks)
    print(f"indexer: {len(docs)} documents -> {written} chunks in '{cfg.collection}' "
          f"({time.time() - started:.1f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
