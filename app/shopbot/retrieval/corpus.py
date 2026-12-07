"""Read the Markdown corpus: front matter + body for each document."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass
class Document:
    doc_id: str
    title: str
    category: str
    status: str
    updated: str
    body: str
    path: str


def load_corpus(corpus_dir: Path) -> list[Document]:
    docs = []
    for path in sorted(Path(corpus_dir).rglob("*.md")):
        raw = path.read_text(encoding="utf-8")
        meta, body = {}, raw
        if raw.startswith("---"):
            _, front, body = raw.split("---", 2)
            meta = yaml.safe_load(front) or {}
        docs.append(Document(
            doc_id=str(meta.get("doc_id", path.stem)),
            title=str(meta.get("title", path.stem)),
            category=str(meta.get("category", path.parent.name)),
            status=str(meta.get("status", "current")),
            updated=str(meta.get("updated", "")),
            body=body.strip(),
            path=str(path.relative_to(corpus_dir)),
        ))
    return docs
