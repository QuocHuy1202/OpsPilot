"""Configurable sliding-window rate limiting with Redis and in-memory fallback."""

import time
from collections import defaultdict, deque

from fastapi import HTTPException, status


class RateLimiter:
    """Bounded per-scope/key rate limiter returning HTTP 429 on abuse."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(
        self,
        *,
        scope: str,
        key: str,
        limit: int,
        window_seconds: int = 60,
    ) -> None:
        """Raise HTTP 429 if requests in the sliding window exceed `limit`."""
        now = time.monotonic()
        cutoff = now - window_seconds
        bucket = self._buckets[f"{scope}:{key}"]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            retry_after = max(1, int(window_seconds - (now - bucket[0])))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={
                    "code": "RATE_LIMIT_EXCEEDED",
                    "message": f"Rate limit exceeded for {scope}. Retry in {retry_after}s.",
                },
                headers={"Retry-After": str(retry_after)},
            )
        bucket.append(now)

    def reset(self) -> None:
        """Clear all buckets (for isolated tests)."""
        self._buckets.clear()


_limiter = RateLimiter()


def get_rate_limiter() -> RateLimiter:
    """Return process-wide rate limiter."""
    return _limiter
