"""Embedding provider abstraction (PostgreSQL FTS baseline; optional semantic embeddings)."""

import hashlib
import math
from typing import Protocol

from app.core.config import get_settings


class EmbeddingProvider(Protocol):
    """Abstract embedding provider interface."""

    @property
    def is_enabled(self) -> bool: ...

    @property
    def model_name(self) -> str: ...

    async def embed_text(self, text: str) -> list[float] | None: ...


class DisabledEmbeddingProvider:
    """Default safe provider when MEMORY_EMBEDDINGS_ENABLED=false or no API key is configured."""

    @property
    def is_enabled(self) -> bool:
        return False

    @property
    def model_name(self) -> str:
        return ""

    async def embed_text(self, text: str) -> list[float] | None:
        return None


class DeterministicTestEmbeddingProvider:
    """Isolated unit-test-only embedding provider (never claimed as real semantic retrieval)."""

    def __init__(self, dimensions: int = 16) -> None:
        self._dim = dimensions

    @property
    def is_enabled(self) -> bool:
        return True

    @property
    def model_name(self) -> str:
        return "deterministic-test-hash-v1"

    async def embed_text(self, text: str) -> list[float] | None:
        digest = hashlib.sha256(text.lower().encode("utf-8")).digest()
        vec = [((digest[i % len(digest)] / 255.0) * 2.0 - 1.0) for i in range(self._dim)]
        norm = math.sqrt(sum(x * x for x in vec)) or 1.0
        return [round(x / norm, 6) for x in vec]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two equal-dimension vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return round(dot / (na * nb), 4)


def get_embedding_provider() -> EmbeddingProvider:
    """Return configured embedding provider or DisabledEmbeddingProvider when unconfigured."""
    cfg = get_settings()
    if not cfg.memory_embeddings_enabled or not cfg.llm_api_key.strip():
        return DisabledEmbeddingProvider()
    return DisabledEmbeddingProvider()
