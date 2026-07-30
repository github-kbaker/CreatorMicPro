"""Idempotent, retry-safe email dispatcher backed by Resend.

Design:
- Every send has an `idempotency_key`. Before dispatching we look up
  `emails.find_one({idempotency_key})`. If a doc exists we return early —
  no duplicate send.
- On success we upsert `{idempotency_key, message_id, template, recipient,
  status: 'sent', related_order_number, created_at}`.
- On transient failures we retry (up to 3 attempts, exponential backoff).
- On permanent failure we still write a `status: 'failed'` doc so the
  same idempotency_key doesn't retry forever on next request.
- If RESEND_API_KEY is unset, we mark the send `status: 'skipped_no_key'`
  and continue — callers keep working.
- We never log the API key. We never expose it in errors.
"""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import Optional

from database import emails
import email_templates as tpl

logger = logging.getLogger(__name__)

_RESEND_KEY = os.environ.get("RESEND_API_KEY", "").strip()
FROM_SUPPORT = f"CreatorMic Pro Support <{os.environ.get('RESEND_FROM_EMAIL', 'support@creatormicpro.com')}>"
FROM_ORDERS = f"CreatorMic Pro Orders <{os.environ.get('RESEND_ORDER_FROM_EMAIL', 'orders@creatormicpro.com')}>"

MAX_ATTEMPTS = 3
BACKOFF_SECONDS = (0.5, 1.5, 4.0)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def _record(idempotency_key: str, patch: dict) -> None:
    patch = {**patch, "updated_at": _now()}
    await emails.update_one(
        {"idempotency_key": idempotency_key},
        {"$set": patch, "$setOnInsert": {"idempotency_key": idempotency_key, "created_at": _now()}},
        upsert=True,
    )


async def _send_with_retry(payload: dict) -> tuple[bool, Optional[str], Optional[str]]:
    """Returns (ok, message_id_or_None, error_or_None)."""
    if not _RESEND_KEY:
        return False, None, "no_api_key"
    import resend

    resend.api_key = _RESEND_KEY
    last_err: Optional[str] = None
    for attempt in range(MAX_ATTEMPTS):
        try:
            result = await asyncio.to_thread(resend.Emails.send, payload)
            msg_id = getattr(result, "id", None) if hasattr(result, "id") else (result or {}).get("id")
            return True, msg_id, None
        except Exception as e:  # noqa: BLE001
            last_err = type(e).__name__
            logger.warning("Resend send attempt %d/%d failed: %s", attempt + 1, MAX_ATTEMPTS, last_err)
            if attempt + 1 < MAX_ATTEMPTS:
                await asyncio.sleep(BACKOFF_SECONDS[attempt])
    return False, None, last_err


async def send_template(
    *,
    idempotency_key: str,
    template_name: str,
    to: str,
    payload: dict,
    from_addr: str = FROM_SUPPORT,
    reply_to: Optional[str] = None,
    related_order_number: Optional[str] = None,
) -> dict:
    """Dispatch a rendered template. Idempotent by idempotency_key.

    Returns {sent: bool, skipped: bool, message_id: str|None, status: str}.
    """
    existing = await emails.find_one({"idempotency_key": idempotency_key})
    if existing and existing.get("status") in {"sent", "delivered"}:
        return {"sent": False, "skipped": True, "message_id": existing.get("message_id"), "status": existing.get("status")}

    body = {
        "from": from_addr,
        "to": [to],
        "subject": payload["subject"],
        "html": payload["html"],
        "text": payload["text"],
    }
    if reply_to:
        body["reply_to"] = reply_to
    if payload.get("tags"):
        body["tags"] = payload["tags"]

    ok, msg_id, err = await _send_with_retry(body)

    doc = {
        "template": template_name,
        "recipient": to,
        "subject": payload["subject"],
        "related_order_number": related_order_number,
    }
    if ok:
        doc.update({"status": "sent", "message_id": msg_id})
    elif err == "no_api_key":
        doc.update({"status": "skipped_no_key"})
    else:
        doc.update({"status": "failed", "last_error": err})
    await _record(idempotency_key, doc)

    logger.info(
        "email %s: template=%s to=%s order=%s message_id=%s",
        doc.get("status"),
        template_name,
        to,
        related_order_number,
        msg_id or "-",
    )
    return {"sent": ok, "skipped": False, "message_id": msg_id, "status": doc.get("status")}


# --------------------------------------------------------------------------- #
# High-level helpers used by routes
# --------------------------------------------------------------------------- #
async def dispatch_contact_ack(contact: dict) -> None:
    payload = tpl.contact_acknowledgment(contact["name"], contact.get("subject"), contact["message"])
    await send_template(
        idempotency_key=f"contact_ack:{contact['id']}",
        template_name="contact_ack",
        to=contact["email"],
        payload=payload,
        from_addr=FROM_SUPPORT,
    )


async def dispatch_contact_alert(contact: dict) -> None:
    payload = tpl.contact_alert(
        contact["name"],
        contact["email"],
        contact.get("subject"),
        contact["message"],
        contact.get("source_page"),
        contact["created_at"],
    )
    await send_template(
        idempotency_key=f"contact_alert:{contact['id']}",
        template_name="contact_alert",
        to=os.environ.get("ORDER_NOTIFICATION_EMAIL", "orders@creatormicpro.com"),
        payload=payload,
        from_addr=FROM_SUPPORT,
        reply_to=contact["email"],
    )


async def dispatch_order_confirmation(order: dict, raw_token: str | None = None) -> None:
    payload = tpl.order_confirmation(order, raw_tracking_token=raw_token)
    await send_template(
        idempotency_key=f"order_confirmation:{order['order_number']}",
        template_name="order_confirmation",
        to=order["email"],
        payload=payload,
        from_addr=FROM_ORDERS,
        related_order_number=order["order_number"],
    )


async def dispatch_internal_order_alert(order: dict) -> None:
    payload = tpl.internal_order_alert(order)
    await send_template(
        idempotency_key=f"internal_order_alert:{order['order_number']}",
        template_name="internal_order_alert",
        to=os.environ.get("ORDER_NOTIFICATION_EMAIL", "orders@creatormicpro.com"),
        payload=payload,
        from_addr=FROM_ORDERS,
        related_order_number=order["order_number"],
    )


async def dispatch_shipping_confirmation(order: dict, raw_token: str | None = None) -> None:
    shipped_at = datetime.now(timezone.utc).strftime("%B %d, %Y")
    payload = tpl.shipping_confirmation(order, shipped_at, raw_tracking_token=raw_token)
    await send_template(
        idempotency_key=f"shipping:{order['order_number']}",
        template_name="shipping_confirmation",
        to=order["email"],
        payload=payload,
        from_addr=FROM_ORDERS,
        related_order_number=order["order_number"],
    )


async def dispatch_status_update(order: dict, new_status: str) -> None:
    if new_status not in {"processing", "delivered", "cancelled"}:
        return
    payload = tpl.order_status_update(order, new_status)
    await send_template(
        idempotency_key=f"status:{order['order_number']}:{new_status}",
        template_name=f"status_{new_status}",
        to=order["email"],
        payload=payload,
        from_addr=FROM_ORDERS,
        related_order_number=order["order_number"],
    )


async def dispatch_refund(order: dict, refund_amount: float, reason: str | None = None) -> None:
    payload = tpl.refund_confirmation(order, refund_amount, reason)
    await send_template(
        idempotency_key=f"refund:{order['order_number']}:{refund_amount:.2f}",
        template_name="refund_confirmation",
        to=order["email"],
        payload=payload,
        from_addr=FROM_ORDERS,
        related_order_number=order["order_number"],
    )


async def dispatch_password_reset(email: str, reset_url: str, expires_minutes: int, request_id: str) -> None:
    payload = tpl.admin_password_reset(reset_url, expires_minutes)
    await send_template(
        idempotency_key=f"pwd_reset:{request_id}",
        template_name="admin_password_reset",
        to=email,
        payload=payload,
        from_addr=FROM_SUPPORT,
    )
