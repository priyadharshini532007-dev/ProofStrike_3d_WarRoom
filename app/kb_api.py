"""
app/kb_api.py - the knowledge base over HTTP (REQ-MP-014/015).
GET /api/kb                     -> manual source, chapters with topics and aspects, coverage (sourced vs unknown)
GET /api/kb/lookup?subject=&aspect=&th=  -> one answer from kb/knowledge.py (Rules Pack value + sources, or unknown)
Used by: frontend/src/ui/KnowledgePage.tsx.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from kb.knowledge import KnowledgeBase, engine_catalog


def make_router(rules) -> APIRouter:
    """The knowledge-base routes: manual coverage and rule look-ups (sourced values or "unknown", never guessed)."""
    router = APIRouter()

    def kb() -> KnowledgeBase:
        return KnowledgeBase(rules, catalog=engine_catalog())

    @router.get("/kb")
    def index():
        k = kb()
        if not k.built:
            raise HTTPException(503, "knowledge base not built: run python tools/build_kb.py <manual.docx>")
        return {"source": k.index["source"], "rules_version": rules.version, "coverage": k.coverage()}

    @router.get("/kb/lookup")
    def lookup(subject: str, aspect: str, th: int | None = None):
        return kb().lookup(subject, aspect, th)

    return router
