"""Secure per-order tracking tokens.

Design:
  - Token = secrets.token_urlsafe(32) → 256 bits of entropy, ~43 URL-safe chars.
  - Nothing derived from order_number, email, timestamp, or database id.
  - Only the SHA-256 hash of the token is persisted (`tracking_token_hash`).
    The raw token is emitted exactly once — inside the customer's order
    confirmation email — and never again.
  - Idempotency: `ensure_tracking_token(order_number)` returns the existing
    raw token on the FIRST call (right after order creation), and returns
    None on subsequent calls (because the raw token is discarded after
    persistence).  The caller (checkout path) captures the token before
    sending the confirmation email.
  - Legacy orders created before this feature landed have no token; they
    keep working through the `(order_number, email)` lookup path, which is
    rate-limited to prevent enumeration.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timezone
from typing import Optional

TOKEN_BYTES = 32  # 256 bits


def new_raw_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def tokens_equal(a: str, b: str) -> bool:
    """Constant-time comparison of two token-hash hex strings."""
    return hmac.compare_digest(a, b)


def masked(raw: str) -> str:
    """Safe representation for logs — first 6 chars + length. NEVER log the raw token."""
    if not raw:
        return "(empty)"
    return f"{raw[:6]}…({len(raw)}c)"


async def issue_token(orders_coll, order_number: str) -> Optional[str]:
    """Attach a new hashed tracking token to the given order, exactly once.

    Returns the raw token on the first call so the caller can email it, or
    ``None`` if the order already has a token (idempotent).
    """
    order = await orders_coll.find_one({"order_number": order_number}, {"_id": 0, "tracking_token_hash": 1})
    if order is None:
        return None
    if order.get("tracking_token_hash"):
        return None

    raw = new_raw_token()
    h = hash_token(raw)
    await orders_coll.update_one(
        {"order_number": order_number, "tracking_token_hash": {"$exists": False}},
        {"$set": {"tracking_token_hash": h, "tracking_token_issued_at": datetime.now(timezone.utc).isoformat()}},
    )
    return raw
