"""Contact, subscribe, order tracking."""
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException

from database import contacts, orders, subscribers
from email_service import send_contact_notification
from models import ContactMessageIn, SubscribeIn

router = APIRouter(prefix="/api")


@router.post("/contact")
async def contact(payload: ContactMessageIn):
    import uuid

    doc = {
        "id": str(uuid.uuid4()),
        **payload.model_dump(),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await contacts.insert_one(doc)
    try:
        send_contact_notification(doc)
    except Exception:
        pass
    return {"ok": True, "id": doc["id"]}


@router.post("/subscribe")
async def subscribe(payload: SubscribeIn):
    import uuid

    existing = await subscribers.find_one({"email": payload.email})
    if existing:
        return {"ok": True, "already_subscribed": True}
    await subscribers.insert_one(
        {
            "id": str(uuid.uuid4()),
            "email": payload.email,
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
    # sanitize fields for public tracking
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
