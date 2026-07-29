"""In-memory sliding-window rate limiter keyed by IP + bucket.

Not persistent across restarts (fine for anti-abuse). For distributed
deployments we would swap the storage to MongoDB or Redis.
"""
from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock

_STORE: dict[tuple[str, str], deque] = defaultdict(deque)
_LOCK = Lock()


def check(bucket: str, key: str, *, limit: int, window_seconds: int) -> bool:
    """Return True if the request is allowed, False if it should be blocked."""
    now = time.time()
    horizon = now - window_seconds
    with _LOCK:
        q = _STORE[(bucket, key)]
        while q and q[0] < horizon:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
    return True
