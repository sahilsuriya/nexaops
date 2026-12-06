"""Local keyword retriever (TF-IDF style). The Retriever protocol is the adapter boundary for Qdrant."""

import math
import re
from dataclasses import asdict, dataclass
from typing import Protocol

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.platform import Chunk, Document

STOP = {"the", "a", "an", "of", "and", "to", "in", "for", "on", "is", "are", "with", "what", "does", "do", "me", "my", "this", "that", "it", "be", "as", "at", "by", "or", "from"}


@dataclass
class Citation:
    source_id: str
    document_id: str
    filename: str
    page: int | None
    section: str | None
    snippet: str
    score: float = 0.0

    def dict(self) -> dict:
        return asdict(self)


class Retriever(Protocol):
    def search(self, db: Session, tenant_id: str, query: str, *, workspaces: list[str] | None = None, document_ids: list[str] | None = None, limit: int = 6) -> list[Citation]: ...


def tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP and len(t) > 1]


class KeywordRetriever:
    def search(self, db, tenant_id, query, *, workspaces=None, document_ids=None, limit=6):
        qt = list(dict.fromkeys(tokens(query)))
        if not qt:
            return []
        stmt = (
            select(Chunk, Document.filename)
            .join(Document, Document.id == Chunk.document_id)
            .where(Chunk.tenant_id == tenant_id, Document.tenant_id == tenant_id, Document.status == "ready")
            .where(or_(*[Chunk.text.ilike(f"%{t}%") for t in qt[:12]]))
            .limit(2000)
        )
        if workspaces:
            stmt = stmt.where(Chunk.workspace.in_(workspaces))
        if document_ids:
            stmt = stmt.where(Chunk.document_id.in_(document_ids))
        rows = db.execute(stmt).all()
        if not rows:
            return []
        docs = [(c, f, tokens(c.text)) for c, f in rows]
        n = len(docs)
        df = {t: sum(1 for _, _, toks in docs if t in toks) for t in qt}
        scored = []
        for chunk, fname, toks in docs:
            score = sum((toks.count(t) / (1 + len(toks) / 50)) * math.log(1 + n / (1 + df[t])) for t in qt if df[t])
            if score > 0:
                scored.append((score, chunk, fname))
        scored.sort(key=lambda x: -x[0])
        return [
            Citation(c.source_id, c.document_id, f, c.page, c.section, c.text[:400], round(s, 3))
            for s, c, f in scored[:limit]
        ]


def get_retriever() -> Retriever:
    return KeywordRetriever()
