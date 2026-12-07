"""Qdrant + local fastembed embeddings behind a two-function interface."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from functools import lru_cache

from qdrant_client import QdrantClient, models

from ..config import settings


@dataclass
class Chunk:
    id: str
    doc_id: str
    text: str
    score: float
    metadata: dict = field(default_factory=dict)


@lru_cache(maxsize=1)
def _embedder():
    from fastembed import TextEmbedding

    cfg = settings()
    return TextEmbedding(cfg.embed_model, cache_dir=cfg.embed_cache)


@lru_cache(maxsize=1)
def _client() -> QdrantClient:
    return QdrantClient(url=settings().qdrant_url, timeout=30)


def index(chunks: list[dict]) -> int:
    """Replace the collection with these chunks. Returns how many were written."""
    cfg = settings()
    client = _client()
    vectors = list(_embedder().passage_embed([c["text"] for c in chunks]))
    if client.collection_exists(cfg.collection):
        client.delete_collection(cfg.collection)
    client.create_collection(cfg.collection, vectors_config=models.VectorParams(
        size=len(vectors[0]), distance=models.Distance.COSINE))
    client.upsert(cfg.collection, points=[
        models.PointStruct(
            id=str(uuid.uuid5(uuid.NAMESPACE_URL, c["id"])),
            vector=v.tolist(),
            payload={"chunk_id": c["id"], "doc_id": c["doc_id"], "text": c["text"], **c["metadata"]},
        ) for c, v in zip(chunks, vectors)
    ], wait=True)
    return len(chunks)


def search(query: str, k: int = 4, filters: dict | None = None, min_score: float | None = None) -> list[Chunk]:
    """Top-k chunks for the query. `filters` is {payload_key: value} (exact match)."""
    cfg = settings()
    vector = next(iter(_embedder().query_embed(query))).tolist()
    qfilter = None
    if filters:
        qfilter = models.Filter(must=[models.FieldCondition(key=key, match=models.MatchValue(value=value))
                                      for key, value in filters.items()])
    hits = _client().query_points(cfg.collection, query=vector, limit=k, query_filter=qfilter,
                                  score_threshold=min_score, with_payload=True).points
    out = []
    for hit in hits:
        payload = dict(hit.payload or {})
        out.append(Chunk(id=payload.pop("chunk_id"), doc_id=payload.pop("doc_id"), text=payload.pop("text"),
                         score=round(float(hit.score), 4), metadata=payload))
    return out
