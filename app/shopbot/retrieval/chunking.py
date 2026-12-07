"""Split documents into chunks for the vector index."""

from __future__ import annotations

from .corpus import Document

CHUNK_SIZE = 1500     # characters
CHUNK_OVERLAP = 0     # characters


def chunk_document(doc: Document) -> list[dict]:
    text = doc.body
    step = CHUNK_SIZE - CHUNK_OVERLAP
    chunks = []
    for n, start in enumerate(range(0, len(text), step)):
        piece = text[start:start + CHUNK_SIZE].strip()
        if not piece:
            continue
        chunks.append({
            "id": f"{doc.doc_id}#{n}",
            "doc_id": doc.doc_id,
            "text": piece,
            "metadata": {"title": doc.title, "category": doc.category, "status": doc.status,
                         "updated": doc.updated, "path": doc.path},
        })
    return chunks


def chunk_corpus(docs: list[Document]) -> list[dict]:
    return [c for d in docs for c in chunk_document(d)]
