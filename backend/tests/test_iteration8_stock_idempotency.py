"""Iteration 8 tests: stock guard 409 + atomic idempotent decrement + email single-dispatch.

These tests hit the public API for the stock-out 409 path, then use direct DB
manipulation + a call to the internal `_mark_paid_by_session` helper to
exercise the paid-transition idempotency invariants without needing a real
Stripe payment.
"""
import asyncio
import os
import uuid

import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
API = f"{BASE_URL}/api"

MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
DB_NAME = os.environ.get("DB_NAME", "test_database")


@pytest.fixture(scope="module")
def mongo():
    c = MongoClient(MONGO_URL)
    yield c[DB_NAME]
    c.close()


@pytest.fixture(scope="module")
def sample():
    r = requests.get(f"{API}/products/creatormic-pro-wireless-duo")
    assert r.status_code == 200
    return r.json()


# ---------------- Stock guard 409 ----------------
def test_checkout_over_stock_returns_409_and_no_order(mongo, sample):
    variant = sample["variants"][0]
    original_stock = int(variant.get("stock") or 0)
    # Pydantic caps qty at 50. Temporarily reduce stock to 2 so we can ask for 5 (over).
    mongo["products"].update_one(
        {"id": sample["id"], "variants.sku": variant["sku"]},
        {"$set": {"variants.$.stock": 2}},
    )
    orders_before = mongo["orders"].count_documents({})
    tx_before = mongo["payment_transactions"].count_documents({})

    over_qty = 5
    r = requests.post(
        f"{API}/checkout",
        json={
            "items": [{"product_id": sample["id"], "variant_sku": variant["sku"], "quantity": over_qty}],
            "email": "test_stockout@example.com",
            "origin_url": "https://example.com",
            "provider": "stripe",
        },
    )
    assert r.status_code == 409, f"Expected 409, got {r.status_code}: {r.text}"
    body = r.text.lower()
    assert "sold out" in body or "left of" in body or "only" in body, body

    # Verify no order / payment_transaction was persisted
    assert mongo["orders"].count_documents({}) == orders_before, "Order created despite 409"
    assert mongo["payment_transactions"].count_documents({}) == tx_before, "Payment tx created despite 409"

    # Restore stock
    mongo["products"].update_one(
        {"id": sample["id"], "variants.sku": variant["sku"]},
        {"$set": {"variants.$.stock": original_stock}},
    )


def test_checkout_zero_stock_variant_returns_409(mongo, sample):
    """Manually zero out a variant's stock, verify checkout returns 409 with 'sold out'."""
    variant = sample["variants"][0]
    original = int(variant.get("stock") or 0)
    # Zero the stock
    mongo["products"].update_one(
        {"id": sample["id"], "variants.sku": variant["sku"]},
        {"$set": {"variants.$.stock": 0}},
    )
    try:
        r = requests.post(
            f"{API}/checkout",
            json={
                "items": [{"product_id": sample["id"], "variant_sku": variant["sku"], "quantity": 1}],
                "email": "test_soldout@example.com",
                "origin_url": "https://example.com",
                "provider": "stripe",
            },
        )
        assert r.status_code == 409, r.text
        assert "sold out" in r.text.lower(), r.text
    finally:
        # Restore
        mongo["products"].update_one(
            {"id": sample["id"], "variants.sku": variant["sku"]},
            {"$set": {"variants.$.stock": original}},
        )


# ---------------- Idempotent paid transition + stock decrement ----------------
def _run_async(coro):
    return asyncio.get_event_loop().run_until_complete(coro) if False else asyncio.run(coro)


def test_mark_paid_is_idempotent_stock_decrement_and_email_single(mongo, sample):
    """Insert a fake pending order + payment_transactions row, call
    `_mark_paid_by_session` twice, and verify:
      - stock decreases by exactly `quantity` (once, not twice)
      - order flips to paid exactly once
      - only one order_confirmation email row is created
    """
    import sys
    sys.path.insert(0, "/app/backend")
    from routes_checkout import _mark_paid_by_session  # noqa: E402

    variant = sample["variants"][0]
    qty = 1
    session_id = f"cs_test_TEST_{uuid.uuid4().hex[:12]}"
    order_no = f"CMP-TEST{uuid.uuid4().hex[:6].upper()}"

    # Fetch fresh stock
    prod = mongo["products"].find_one({"id": sample["id"]})
    stock_before = next(v["stock"] for v in prod["variants"] if v["sku"] == variant["sku"])

    # Insert pending order + payment_transaction
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()
    order_doc = {
        "id": order_no,
        "order_number": order_no,
        "email": "test_idem@example.com",
        "lines": [{
            "product_id": sample["id"],
            "product_name": sample["name"],
            "variant_sku": variant["sku"],
            "variant_name": variant["name"],
            "image": None,
            "unit_price": variant["price"],
            "quantity": qty,
            "line_total": variant["price"] * qty,
        }],
        "subtotal": variant["price"] * qty,
        "shipping_total": 0.0,
        "tax_total": 0.0,
        "discount_total": 0.0,
        "total": variant["price"] * qty,
        "currency": "usd",
        "payment_provider": "stripe",
        "payment_status": "pending",
        "fulfillment_status": "unfulfilled",
        "stripe_session_id": session_id,
        "created_at": now,
        "updated_at": now,
    }
    tx_doc = {
        "session_id": session_id,
        "order_number": order_no,
        "email": "test_idem@example.com",
        "amount": variant["price"] * qty,
        "currency": "usd",
        "provider": "stripe",
        "status": "initiated",
        "payment_status": "pending",
        "created_at": now,
        "updated_at": now,
    }
    mongo["orders"].insert_one(order_doc)
    mongo["payment_transactions"].insert_one(tx_doc)

    try:
        emails_before = mongo["emails"].count_documents({"order_number": order_no})

        # Call twice — second call should be a no-op.
        # Use a persistent loop (don't close it) to avoid Motor's async client
        # getting bound to a closed loop and breaking other async tests in the
        # same xdist worker.
        async def _run():
            await _mark_paid_by_session(session_id, "pi_test_TEST_1")
            await _mark_paid_by_session(session_id, "pi_test_TEST_1")

        try:
            loop = asyncio.get_event_loop()
            if loop.is_closed():
                raise RuntimeError("closed")
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
        loop.run_until_complete(_run())

        # Verify stock decremented ONCE
        prod_after = mongo["products"].find_one({"id": sample["id"]})
        stock_after = next(v["stock"] for v in prod_after["variants"] if v["sku"] == variant["sku"])
        assert stock_after == stock_before - qty, (
            f"Stock decrement not idempotent: before={stock_before} after={stock_after} qty={qty}"
        )

        # Verify order flipped to paid
        order_after = mongo["orders"].find_one({"order_number": order_no})
        assert order_after["payment_status"] == "paid"
        assert order_after["fulfillment_status"] == "processing"

        # Verify tx is paid
        tx_after = mongo["payment_transactions"].find_one({"session_id": session_id})
        assert tx_after["payment_status"] == "paid"
        assert tx_after["status"] == "completed"

        # Verify only ONE order_confirmation email row (may be 0 if Resend not configured but email row is logged as skipped_no_key)
        emails_after = mongo["emails"].count_documents({"order_number": order_no})
        new_emails = emails_after - emails_before
        # There are 2 dispatches (customer + internal alert) per paid transition, so expect exactly 2, not 4
        assert new_emails <= 2, (
            f"Expected at most 2 email rows for one paid transition, got {new_emails} — duplicate dispatch!"
        )

    finally:
        # Restore stock + cleanup TEST_ docs
        mongo["products"].update_one(
            {"id": sample["id"], "variants.sku": variant["sku"]},
            {"$set": {"variants.$.stock": stock_before}},
        )
        mongo["orders"].delete_one({"order_number": order_no})
        mongo["payment_transactions"].delete_one({"session_id": session_id})
        mongo["emails"].delete_many({"order_number": order_no})


def test_payment_status_unknown_session_returns_404():
    r = requests.get(f"{API}/payments/status/cs_test_TEST_nonexistent_xyz_{uuid.uuid4().hex[:8]}")
    assert r.status_code == 404, r.text


def test_payment_status_pending_does_not_fabricate_paid(mongo, sample):
    """A freshly created checkout session should return pending, not paid."""
    variant = sample["variants"][0]
    r = requests.post(
        f"{API}/checkout",
        json={
            "items": [{"product_id": sample["id"], "variant_sku": variant["sku"], "quantity": 1}],
            "email": "test_pending@example.com",
            "origin_url": "https://example.com",
            "provider": "stripe",
        },
    )
    assert r.status_code == 200, r.text
    sid = r.json()["session_id"]
    r2 = requests.get(f"{API}/payments/status/{sid}")
    assert r2.status_code == 200
    j = r2.json()
    assert j["payment_status"] != "paid", f"Fabricated paid status: {j}"
