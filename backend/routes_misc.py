"""Contact, subscribe, order tracking."""
import hashlib
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request

from database import contacts, orders, subscribers
from email_service import dispatch_contact_ack, dispatch_contact_alert
from models import ContactMessageIn, SubscribeIn
from rate_limit import check as rate_check

router = APIRouter(prefix="/api")


def _client_ip(req: Request) -> str:
    xf = req.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return xf or (req.client.host if req.client else "unknown")


def _fingerprint(name: str, email: str, message: str) -> str:
    return hashlib.sha256(f"{email.lower()}|{name}|{message}".encode()).hexdigest()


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


@router.get("/orders/track")
async def track_order(order_number: str, email: str):
    order = await orders.find_one(
        {"order_number": order_number, "email": {"$regex": f"^{email}$", "$options": "i"}},
        {"_id": 0},
    )
    if not order:
        raise HTTPException(404, "Order not found. Check the order number and email address.")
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
