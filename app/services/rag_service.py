from __future__ import annotations

import re
from collections import Counter

from sqlalchemy.orm import Session

from app.config import settings
from app.models import KnowledgeChunk


def _tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[^a-zA-Z0-9\u4e00-\u9fa5]+", (text or "").lower()) if t]


def _score(query: str, doc: str) -> int:
    q = Counter(_tokens(query))
    d = Counter(_tokens(doc))
    return sum(min(q[k], d[k]) for k in q)


def retrieve_knowledge(db: Session, query_text: str, source_types: list[str] | None = None) -> list[dict]:
    qry = db.query(KnowledgeChunk)
    if source_types:
        qry = qry.filter(KnowledgeChunk.source_type.in_(source_types))
    rows = qry.all()

    ranked = sorted(rows, key=lambda r: _score(query_text, r.chunk_text), reverse=True)
    top_k = ranked[: settings.rag_top_k]
    return [
        {
            "chunk_id": row.id,
            "source_type": row.source_type,
            "source_id": row.source_id,
            "chunk_text": row.chunk_text[:500],
            "metadata": row.metadata_json or {},
        }
        for row in top_k
    ]
