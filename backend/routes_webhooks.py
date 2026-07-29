"""Resend webhook endpoint. Uses Svix for signature verification.

Resend signs every webhook with the endpoint's signing secret using the
Svix HMAC format. We verify the signature before processing and reject
any unsigned or invalid delivery.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request

from database import email_events, emails

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")


@router.post("/webhooks/resend")
async def resend_webhook(request: Request):
    secret = os.environ.get("RESEND_WEBHOOK_SECRET", "").strip()
    if not secret:
        # Do not accept unsigned traffic in production.
        raise HTTPException(503, "Webhook secret is not configured on this environment.")

    raw = await request.body()
    headers = {k.lower(): v for k, v in request.headers.items()}

    # Verify with Svix
    try:
        from svix.webhooks import Webhook, WebhookVerificationError
    except ImportError:
        raise HTTPException(500, "svix package missing")

    try:
        wh = Webhook(secret)
        event = wh.verify(raw, headers)
    except WebhookVerificationError as e:
        logger.warning("Resend webhook signature verification failed: %s", type(e).__name__)
        raise HTTPException(401, "Invalid signature")

    event_id = headers.get("svix-id") or event.get("id") or ""
    if not event_id:
        raise HTTPException(400, "Missing event id")

    event_type = event.get("type", "")
    data = event.get("data", {}) or {}
    message_id = data.get("email_id") or data.get("id")
    to = data.get("to")
    if isinstance(to, list):
        to = to[0] if to else None

    # Idempotent insert on svix-id
    existing = await email_events.find_one({"svix_id": event_id})
    if existing:
        return {"ok": True, "duplicate": True}

    now = datetime.now(timezone.utc).isoformat()
    await email_events.insert_one(
        {
            "svix_id": event_id,
            "type": event_type,
            "message_id": message_id,
            "recipient": to,
            "received_at": now,
            "raw_type": event_type,
        }
    )

    # Update the parent email doc's delivery status
    if message_id:
        status_map = {
            "email.sent": "sent",
            "email.delivered": "delivered",
            "email.delivery_delayed": "delivery_delayed",
            "email.bounced": "bounced",
            "email.complained": "complained",
            "email.failed": "failed",
        }
        mapped = status_map.get(event_type)
        if mapped:
            await emails.update_one(
                {"message_id": message_id},
                {"$set": {"status": mapped, "delivery_updated_at": now}},
            )

    logger.info("Resend webhook stored: type=%s message_id=%s to=%s", event_type, message_id, to)
    return {"ok": True}
