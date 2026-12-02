"""Workspace-scoped lexical and optional hybrid memory retrieval with RRF ranking."""

import re

from app.memory.contracts import (
    MemoryRecord,
    MemoryRetrievalItem,
    MemoryRetrievalQuery,
    MemoryRetrievalResult,
)
from app.memory.embeddings import EmbeddingProvider, cosine_similarity, get_embedding_provider

_TOKEN_RE = re.compile(r"[a-z0-9_]+")


def _tokenize(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(text.lower()))


def score_lexical(query_tokens: set[str], record: MemoryRecord) -> float:
    """Compute bounded lexical overlap score weighted by verification quality."""
    if not query_tokens:
        return 0.0
    doc_text = " ".join(
        [
            record.title,
            record.summary,
            record.root_cause_summary,
            record.service_name,
            " ".join(record.symptoms),
        ]
    )
    doc_tokens = _tokenize(doc_text)
    if not doc_tokens:
        return 0.0
    overlap = len(query_tokens & doc_tokens)
    if overlap == 0:
        return 0.0
    base = overlap / max(1, len(query_tokens))
    quality_boost = 1.25 if record.status == "VERIFIED" else 0.9
    return round(min(1.0, base * quality_boost), 4)


async def retrieve_memories(
    *,
    query: MemoryRetrievalQuery,
    candidates: list[MemoryRecord],
    embedding_provider: EmbeddingProvider | None = None,
    candidate_embeddings: dict[str, list[float]] | None = None,
) -> MemoryRetrievalResult:
    """Retrieve and rank workspace-scoped memories using lexical FTS or hybrid RRF."""
    # Enforce workspace & lifecycle isolation BEFORE ranking
    eligible: list[MemoryRecord] = []
    for rec in candidates:
        if rec.workspace_id != query.workspace_id:
            continue
        if rec.status in ("STALE", "SUPERSEDED", "REJECTED", "ARCHIVED"):
            continue
        if not query.include_unverified and rec.status not in (
            "VERIFIED",
            "UNVERIFIED",
            "REVIEW_REQUIRED",
        ):
            continue
        if rec.memory_type not in query.memory_types:
            continue
        if query.service_name and rec.service_name and rec.service_name != query.service_name:
            continue
        eligible.append(rec)

    q_tokens = _tokenize(query.query_text)
    lex_scored: list[tuple[MemoryRecord, float]] = []
    for rec in eligible:
        sc = score_lexical(q_tokens, rec)
        if sc > 0:
            lex_scored.append((rec, sc))
    lex_scored.sort(key=lambda x: x[1], reverse=True)
    lex_rank = {rec.memory_id: idx + 1 for idx, (rec, _) in enumerate(lex_scored)}

    emb_prov = embedding_provider or get_embedding_provider()
    use_semantic = emb_prov.is_enabled and bool(candidate_embeddings)
    sem_rank: dict[str, int] = {}
    sem_scores: dict[str, float] = {}
    if use_semantic and candidate_embeddings:
        q_vec = await emb_prov.embed_text(query.query_text)
        if q_vec:
            sem_list: list[tuple[MemoryRecord, float]] = []
            for rec in eligible:
                vec = candidate_embeddings.get(rec.memory_id)
                if vec:
                    sim = cosine_similarity(q_vec, vec)
                    if sim > 0:
                        sem_list.append((rec, sim))
                        sem_scores[rec.memory_id] = sim
            sem_list.sort(key=lambda x: x[1], reverse=True)
            sem_rank = {rec.memory_id: idx + 1 for idx, (rec, _) in enumerate(sem_list)}
        else:
            use_semantic = False

    # Reciprocal Rank Fusion (k=60)
    k = 60.0
    items: list[MemoryRetrievalItem] = []
    lex_map = {r.memory_id: s for r, s in lex_scored}
    for rec in eligible:
        mid = rec.memory_id
        if mid not in lex_rank and mid not in sem_rank:
            continue
        rrf = 0.0
        if mid in lex_rank:
            rrf += 1.0 / (k + lex_rank[mid])
        if mid in sem_rank:
            rrf += 1.0 / (k + sem_rank[mid])
        items.append(
            MemoryRetrievalItem(
                memory=rec,
                lexical_score=lex_map.get(mid, 0.0),
                semantic_score=sem_scores.get(mid) if use_semantic else None,
                fused_score=round(rrf, 6),
                explanation=(
                    f"status={rec.status}, outcome={rec.outcome_label}, "
                    f"lex={lex_map.get(mid, 0.0)}"
                    + (f", sem={sem_scores.get(mid, 0.0)}" if use_semantic else "")
                ),
            )
        )

    items.sort(key=lambda i: i.fused_score, reverse=True)
    truncated = len(items) > query.top_k
    return MemoryRetrievalResult(
        retrieval_mode="hybrid" if use_semantic else "lexical",
        semantic_status="ENABLED" if use_semantic else "BLOCKED",
        items=items[: query.top_k],
        total_candidates=len(eligible),
        truncated_by_budget=truncated,
    )
