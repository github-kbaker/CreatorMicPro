"""Iteration 5 integration check: _mark_paid_by_session should queue
both order_confirmation and internal_order_alert emails with status
'skipped_no_key' (RESEND_API_KEY is unset in preview)."""
import asyncio
import sys
import uuid
from datetime import datetime, timezone

sys.path.insert(0, "/app/backend")

from database import orders, emails, payment_transactions  # noqa: E402
from routes_checkout import _mark_paid_by_session  # noqa: E402


async def _flow():
    order_number = "CMP-TEST" + uuid.uuid4().hex[:4].upper()
    session_id = "cs_test_" + uuid.uuid4().hex
    order_doc = {
        "id": str(uuid.uuid4()),
        "order_number": order_number,
        "customer_email": "test_it5@example.com",
        "email": "test_it5@example.com",
        "customer_name": "IT5 Tester",
        "items": [{"product_id": "p1", "variant_sku": "sku1", "name": "X",
                   "quantity": 1, "unit_price": 10.0, "line_total": 10.0}],
        "lines": [{"product_id": "p1", "variant_sku": "sku1",
                   "product_name": "Test Product", "variant_name": "Default",
                   "quantity": 1, "unit_price": 10.0, "line_total": 10.0}],
        "subtotal": 10.0, "discount": 0.0, "tax": 0.0, "shipping_cost": 0.0,
        "total": 10.0, "currency": "usd",
        "status": "pending", "payment_status": "pending",
        "shipping_status": "pending",
        "stripe_session_id": session_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await orders.insert_one(order_doc)
    await payment_transactions.insert_one({
        "id": str(uuid.uuid4()),
        "session_id": session_id,
        "payment_status": "pending",
        "status": "initiated",
        "amount": 10.0,
        "currency": "usd",
        "created_at": datetime.now(timezone.utc).isoformat(),
    })
    try:
        await _mark_paid_by_session(session_id, "pi_test_it5")

        conf_key = f"order_confirmation:{order_number}"
        alert_key = f"internal_order_alert:{order_number}"
        conf = await emails.find_one({"idempotency_key": conf_key}, {"_id": 0})
        alert = await emails.find_one({"idempotency_key": alert_key}, {"_id": 0})
        assert conf is not None, f"missing {conf_key}"
        assert alert is not None, f"missing {alert_key}"
        assert conf["status"] == "skipped_no_key", conf
        assert alert["status"] == "skipped_no_key", alert

        updated = await orders.find_one({"order_number": order_number}, {"_id": 0})
        assert updated["payment_status"] == "paid"
        assert updated.get("tracking_token_hash"), "issue_token should have set hash"
        print("OK:", conf_key, alert_key)
    finally:
        await orders.delete_many({"order_number": order_number})
        await payment_transactions.delete_many({"session_id": session_id})
        await emails.delete_many({"idempotency_key": {"$in": [
            f"order_confirmation:{order_number}",
            f"internal_order_alert:{order_number}",
        ]}})


def test_mark_paid_by_session_queues_both_emails():
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    loop.run_until_complete(_flow())
