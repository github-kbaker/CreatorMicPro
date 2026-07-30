"""Contact, subscribe, order tracking."""
import hashlib
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request

from database import contacts, orders, subscribers
from email_service import dispatch_contact_ack, dispatch_contact_alert
from models import ContactMessageIn, SubscribeIn
from rate_limit import check as rate_check
import tracking_tokens

router = APIRouter(prefix="/api")


def _client_ip(req: Request) -> str:
    xf = req.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return xf or (req.client.host if req.client else "unknown")


def _fingerprint(name: str, email: str, message: str) -> str:
    return hashlib.sha256(f"{email.lower()}|{name}|{message}".encode()).hexdigest()


def _public_order(order: dict) -> dict:
    """Return only customer-safe fields.  Never expose internal db ids, IPs,
    supplier fields, discount fingerprints, payment intent ids, etc."""
    return {
        "order_number": order["order_number"],
        "email": order["email"],
        "payment_status": order.get("payment_status"),
        "fulfillment_status": order.get("fulfillment_status"),
        "tracking_number": order.get("tracking_number"),
        "shipping_carrier": order.get("shipping_carrier"),
        "lines": [
            {
                "product_name": l["product_name"],
                "variant_name": l["variant_name"],
                "quantity": l["quantity"],
                "image": l.get("image"),
                "line_total": l["line_total"],
            }
            for l in order["lines"]
        ],
        "total": order["total"],
        "created_at": order["created_at"],
    }


@router.post("/contact")
async def contact(payload: ContactMessageIn, request: Request):
    ip = _client_ip(request)
    # Rate limit: max 5 contacts per IP per 10 minutes
    if not rate_check("contact", ip, limit=5, window_seconds=600):
        raise HTTPException(429, "Too many messages — please try again in a few minutes.")

    # Duplicate window: same fingerprint within 5 minutes is rejected
    fp = _fingerprint(payload.name, payload.email, payload.message)
    since = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    dup = await contacts.find_one({"fingerprint": fp, "created_at": {"$gte": since}})
    if dup:
        return {"ok": True, "id": dup["id"], "duplicate": True}

    source_page = request.headers.get("x-source-page") or payload.source_page or None

    doc = {
        "id": str(uuid.uuid4()),
        "name": payload.name.strip()[:200],
        "email": payload.email.lower(),
        "subject": (payload.subject or "").strip()[:300] or None,
        "message": payload.message.strip()[:5000],
        "source_page": source_page,
        "ip": ip,
        "fingerprint": fp,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await contacts.insert_one(doc)

    # Fire-and-forget emails (idempotent). Exceptions are swallowed inside dispatch fns.
    try:
        await dispatch_contact_alert(doc)
    except Exception:  # noqa: BLE001
        pass
    try:
        await dispatch_contact_ack(doc)
    except Exception:  # noqa: BLE001
        pass

    return {"ok": True, "id": doc["id"]}


@router.post("/subscribe")
async def subscribe(payload: SubscribeIn):
    existing = await subscribers.find_one({"email": payload.email.lower()})
    if existing:
        return {"ok": True, "already_subscribed": True}
    await subscribers.insert_one(
        {
            "id": str(uuid.uuid4()),
            "email": payload.email.lower(),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    return {"ok": True}


# --------------------------------------------------------------------------- #
# Order tracking
# --------------------------------------------------------------------------- #
@router.get("/orders/track/{token}")
async def track_order_by_token(token: str, request: Request):
    """Secure tracking: caller presents the raw token that was emailed to
    them. We look up by the token's SHA-256 hash — the raw token is never
    stored, so a DB leak alone cannot reveal any tracking URL.
    """
    ip = _client_ip(request)
    if not rate_check("track_token", ip, limit=30, window_seconds=900):
        raise HTTPException(429, "Too many requests. Please wait a few minutes.")

    if not token or len(token) < 20 or len(token) > 200:
        # Do not leak whether the token exists — same generic error.
        raise HTTPException(404, "Order not found.")

    expected_hash = tracking_tokens.hash_token(token)
    order = await orders.find_one({"tracking_token_hash": expected_hash}, {"_id": 0})
    if not order:
        raise HTTPException(404, "Order not found.")

    return _public_order(order)


@router.get("/orders/track")
async def track_order_legacy(order_number: str, email: str, request: Request):
    """Legacy tracking for orders created before secure tokens shipped, and
    a customer-service fallback for people who lost their emailed link.

    Rate-limited (10 per IP per 15 min) to prevent enumeration attacks
    against the human-readable order number space.
    """
    ip = _client_ip(request)
    if not rate_check("track_legacy", ip, limit=10, window_seconds=900):
        raise HTTPException(429, "Too many requests. Please wait a few minutes.")

    if not order_number or not email or len(order_number) > 32 or len(email) > 254:
        raise HTTPException(404, "Order not found. Check the order number and email address.")

    # Case-insensitive exact match on email; strict equality on order number.
    order = await orders.find_one(
        {"order_number": order_number, "email": email.lower()},
        {"_id": 0},
    )
    if not order:
        # Generic error — same wording whether the number exists or not.
        raise HTTPException(404, "Order not found. Check the order number and email address.")
    return _public_order(order)
