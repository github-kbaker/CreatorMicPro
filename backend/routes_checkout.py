"""Checkout routes: Stripe Checkout Sessions + PayPal Orders (sandbox)."""
import logging
import os
import secrets
import string
from datetime import datetime, timezone
from typing import List

import httpx
import stripe
from fastapi import APIRouter, HTTPException, Request

from database import coupons, orders, payment_transactions, products
from email_service import dispatch_internal_order_alert, dispatch_order_confirmation
from models import CartLineIn, CheckoutRequest, OrderLine
import tracking_tokens

logger = logging.getLogger(__name__)

stripe.api_key = os.environ.get("STRIPE_SECRET_KEY") or "sk_test_emergent"
STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "")

PAYPAL_MODE = os.environ.get("PAYPAL_MODE", "sandbox")
PAYPAL_API_BASE = (
    "https://api-m.sandbox.paypal.com" if PAYPAL_MODE == "sandbox" else "https://api-m.paypal.com"
)

router = APIRouter(prefix="/api")


_ORDER_NUMBER_ALPHABET = string.ascii_uppercase + string.digits


def _order_number() -> str:
    # Use cryptographically-secure randomness so order numbers cannot be
    # guessed or enumerated by an attacker probing /api/orders/track.
    return "CMP-" + "".join(secrets.choice(_ORDER_NUMBER_ALPHABET) for _ in range(8))


async def _build_lines(items: List[CartLineIn]) -> tuple[List[OrderLine], float]:
    lines: List[OrderLine] = []
    subtotal = 0.0
    for item in items:
        product = await products.find_one({"id": item.product_id}, {"_id": 0})
        if not product:
            raise HTTPException(400, f"Product not found: {item.product_id}")
        variant = next((v for v in product["variants"] if v["sku"] == item.variant_sku), None)
        if not variant:
            raise HTTPException(400, f"Variant not found: {item.variant_sku}")
        # Inventory guard — reject before we ever hit Stripe/PayPal so the
        # buyer sees a clear error instead of a checkout page for something
        # we cannot fulfill.
        available = int(variant.get("stock") or 0)
        if available < item.quantity:
            raise HTTPException(
                409,
                f"Only {available} left of {product['name']} — {variant['name']}."
                if available > 0
                else f"{product['name']} — {variant['name']} is sold out.",
            )
        line_total = round(variant["price"] * item.quantity, 2)
        subtotal += line_total
        lines.append(
            OrderLine(
                product_id=product["id"],
                product_name=product["name"],
                variant_sku=variant["sku"],
                variant_name=variant["name"],
                image=product["images"][0] if product["images"] else None,
                unit_price=variant["price"],
                quantity=item.quantity,
                line_total=line_total,
                supplier_sku=variant.get("supplier_sku"),
                supplier_product_id=variant.get("supplier_product_id"),
                cost=variant.get("cost"),
            )
        )
    return lines, round(subtotal, 2)


async def _decrement_stock(order_lines: list) -> None:
    """Atomically reduce variant stock for each line in a paid order.

    Uses a conditional update guarded by `variants.stock >= qty` so we never
    drive inventory negative even under concurrent webhook + status-poll
    races. Callers must only invoke this from an idempotent code path
    (guarded by `payment_status != paid` transitions).
    """
    for line in order_lines:
        product_id = line.get("product_id") if isinstance(line, dict) else line.product_id
        variant_sku = line.get("variant_sku") if isinstance(line, dict) else line.variant_sku
        quantity = int(line.get("quantity") if isinstance(line, dict) else line.quantity)
        await products.update_one(
            {
                "id": product_id,
                "variants": {"$elemMatch": {"sku": variant_sku, "stock": {"$gte": quantity}}},
            },
            {"$inc": {"variants.$.stock": -quantity}},
        )


async def _apply_coupon(code: str | None, subtotal: float) -> tuple[float, str | None]:
    if not code:
        return 0.0, None
    c = await coupons.find_one({"code": code.upper(), "active": True})
    if not c:
        return 0.0, None
    if subtotal < c.get("min_subtotal", 0):
        return 0.0, None
    if c["discount_type"] == "percent":
        return round(subtotal * (c["amount"] / 100), 2), c["code"]
    return round(min(c["amount"], subtotal), 2), c["code"]


@router.post("/checkout")
async def create_checkout(payload: CheckoutRequest, request: Request):
    lines, subtotal = await _build_lines(payload.items)
    discount, coupon_code = await _apply_coupon(payload.coupon_code, subtotal)
    shipping = 0.0 if subtotal >= 50 else 6.99
    total = round(subtotal - discount + shipping, 2)

    order_no = _order_number()
    order_doc = {
        "id": order_no,
        "order_number": order_no,
        "email": payload.email,
        "lines": [l.model_dump() for l in lines],
        "subtotal": subtotal,
        "shipping_total": shipping,
        "tax_total": 0.0,
        "discount_total": discount,
        "total": total,
        "currency": "usd",
        "coupon_code": coupon_code,
        "payment_provider": payload.provider,
        "payment_status": "pending",
        "fulfillment_status": "unfulfilled",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    if payload.provider == "stripe":
        line_items = [
            {
                "price_data": {
                    "currency": "usd",
                    "product_data": {"name": f"{l.product_name} — {l.variant_name}"},
                    "unit_amount": int(round(l.unit_price * 100)),
                },
                "quantity": l.quantity,
            }
            for l in lines
        ]
        if shipping > 0:
            line_items.append(
                {
                    "price_data": {
                        "currency": "usd",
                        "product_data": {"name": "Shipping"},
                        "unit_amount": int(round(shipping * 100)),
                    },
                    "quantity": 1,
                }
            )
        session_kwargs = dict(
            line_items=line_items,
            mode="payment",
            success_url=f"{payload.origin_url}/payment/success?session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=f"{payload.origin_url}/payment/cancel",
            customer_email=payload.email,
            metadata={"order_number": order_no, "coupon": coupon_code or ""},
        )
        if discount > 0:
            # Stripe expects discount to be applied via coupon objects, so we adjust as a negative line item.
            # Instead of that, we bake the discount into the price by reducing line items proportionally is complex.
            # Simplest: create an inline coupon.
            try:
                coupon = stripe.Coupon.create(amount_off=int(round(discount * 100)), currency="usd", duration="once")
                session_kwargs["discounts"] = [{"coupon": coupon.id}]
            except stripe.error.StripeError:
                pass
        try:
            session = stripe.checkout.Session.create(**session_kwargs)
        except stripe.error.StripeError as e:
            raise HTTPException(500, f"Stripe error: {e.user_message or str(e)}")

        order_doc["stripe_session_id"] = session.id
        await orders.insert_one(order_doc)
        await payment_transactions.insert_one(
            {
                "session_id": session.id,
                "order_number": order_no,
                "email": payload.email,
                "amount": total,
                "currency": "usd",
                "provider": "stripe",
                "status": "initiated",
                "payment_status": "pending",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        return {"provider": "stripe", "checkout_url": session.url, "session_id": session.id, "order_number": order_no}

    elif payload.provider == "paypal":
        client_id = os.environ.get("PAYPAL_CLIENT_ID", "")
        secret = os.environ.get("PAYPAL_CLIENT_SECRET", "")
        if not client_id or not secret:
            raise HTTPException(503, "PayPal not configured. Please add credentials to enable PayPal checkout.")
        async with httpx.AsyncClient(timeout=30) as client:
            token_r = await client.post(
                f"{PAYPAL_API_BASE}/v1/oauth2/token",
                auth=(client_id, secret),
                data={"grant_type": "client_credentials"},
                headers={"Accept": "application/json"},
            )
            token_r.raise_for_status()
            access_token = token_r.json()["access_token"]

            order_r = await client.post(
                f"{PAYPAL_API_BASE}/v2/checkout/orders",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json",
                },
                json={
                    "intent": "CAPTURE",
                    "purchase_units": [
                        {
                            "reference_id": order_no,
                            "amount": {"currency_code": "USD", "value": f"{total:.2f}"},
                        }
                    ],
                    "application_context": {
                        "return_url": f"{payload.origin_url}/payment/success?paypal_order_id={{id}}",
                        "cancel_url": f"{payload.origin_url}/payment/cancel",
                        "brand_name": "CreatorMic Pro",
                        "user_action": "PAY_NOW",
                    },
                },
            )
            order_r.raise_for_status()
            pp = order_r.json()
        order_doc["paypal_order_id"] = pp["id"]
        await orders.insert_one(order_doc)
        approve_url = next((l["href"] for l in pp.get("links", []) if l["rel"] == "approve"), None)
        return {"provider": "paypal", "checkout_url": approve_url, "paypal_order_id": pp["id"], "order_number": order_no}

    raise HTTPException(400, "Unknown provider")


@router.get("/payments/status/{session_id}")
async def get_status(session_id: str):
    record = await payment_transactions.find_one({"session_id": session_id}, {"_id": 0})
    if not record:
        raise HTTPException(404, "Transaction not found")

    if record.get("payment_status") != "paid":
        try:
            s = stripe.checkout.Session.retrieve(session_id)
            if s.payment_status == "paid" or s.status == "complete":
                await _mark_paid_by_session(session_id, s.payment_intent)
                record = await payment_transactions.find_one({"session_id": session_id}, {"_id": 0})
        except stripe.error.StripeError:
            pass
    return {
        "session_id": record["session_id"],
        "status": record["status"],
        "payment_status": record["payment_status"],
        "order_number": record.get("order_number"),
    }


async def _mark_paid_by_session(session_id: str, payment_intent: str | None) -> None:
    now = datetime.now(timezone.utc).isoformat()
    r = await payment_transactions.update_one(
        {"session_id": session_id, "payment_status": {"$ne": "paid"}},
        {
            "$set": {
                "status": "completed",
                "payment_status": "paid",
                "stripe_payment_intent_id": payment_intent,
                "updated_at": now,
            }
        },
    )
    if r.modified_count == 0:
        return
    order = await orders.find_one_and_update(
        {"stripe_session_id": session_id},
        {"$set": {"payment_status": "paid", "fulfillment_status": "processing", "updated_at": now}},
        return_document=True,
        projection={"_id": 0},
    )
    if order:
        # Idempotent: only reached the first time this session flips to paid.
        try:
            await _decrement_stock(order.get("lines", []))
        except Exception:  # noqa: BLE001
            logger.exception("Stock decrement failed for order %s", order.get("order_number"))
        try:
            raw_token = await tracking_tokens.issue_token(orders, order["order_number"])
            await dispatch_order_confirmation(order, raw_token=raw_token)
            await dispatch_internal_order_alert(order)
        except Exception:  # noqa: BLE001
            logger.exception("Email dispatch failed")


@router.post("/stripe/webhook")
async def stripe_webhook(request: Request):
    payload = await request.body()
    sig = request.headers.get("stripe-signature", "")
    try:
        event = stripe.Webhook.construct_event(payload, sig, STRIPE_WEBHOOK_SECRET)
    except stripe.error.SignatureVerificationError:
        raise HTTPException(400, "Invalid signature")
    obj, t = event["data"]["object"], event["type"]
    if t == "checkout.session.completed":
        await _mark_paid_by_session(obj["id"], obj.get("payment_intent"))
    elif t == "checkout.session.async_payment_succeeded":
        await _mark_paid_by_session(obj["id"], obj.get("payment_intent"))
    elif t == "checkout.session.async_payment_failed":
        await orders.update_one({"stripe_session_id": obj["id"]}, {"$set": {"payment_status": "failed"}})
    elif t == "charge.refunded":
        await orders.update_one(
            {"stripe_session_id": obj.get("payment_intent")},
            {"$set": {"payment_status": "refunded"}},
        )
    return {"status": "ok"}


@router.post("/paypal/capture/{paypal_order_id}")
async def paypal_capture(paypal_order_id: str):
    client_id = os.environ.get("PAYPAL_CLIENT_ID", "")
    secret = os.environ.get("PAYPAL_CLIENT_SECRET", "")
    if not client_id or not secret:
        raise HTTPException(503, "PayPal not configured")
    async with httpx.AsyncClient(timeout=30) as client:
        token_r = await client.post(
            f"{PAYPAL_API_BASE}/v1/oauth2/token",
            auth=(client_id, secret),
            data={"grant_type": "client_credentials"},
        )
        token_r.raise_for_status()
        access_token = token_r.json()["access_token"]
        cap_r = await client.post(
            f"{PAYPAL_API_BASE}/v2/checkout/orders/{paypal_order_id}/capture",
            headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"},
        )
        cap_r.raise_for_status()
        data = cap_r.json()

    status = data.get("status")
    if status == "COMPLETED":
        now = datetime.now(timezone.utc).isoformat()
        # Guarded transition — only the first successful capture flips the
        # order to paid, so duplicate PayPal redirects or webhook retries
        # can't send confirmation emails or decrement inventory twice.
        order = await orders.find_one_and_update(
            {"paypal_order_id": paypal_order_id, "payment_status": {"$ne": "paid"}},
            {"$set": {"payment_status": "paid", "fulfillment_status": "processing", "updated_at": now}},
            return_document=True,
            projection={"_id": 0},
        )
        if order:
            try:
                await _decrement_stock(order.get("lines", []))
            except Exception:  # noqa: BLE001
                logger.exception("Stock decrement failed for order %s", order.get("order_number"))
            try:
                raw_token = await tracking_tokens.issue_token(orders, order["order_number"])
                await dispatch_order_confirmation(order, raw_token=raw_token)
                await dispatch_internal_order_alert(order)
            except Exception:  # noqa: BLE001
                logger.exception("Email dispatch failed")
            return {"status": "paid", "order_number": order["order_number"]}
        # Already paid — return the existing order number so the frontend
        # can still show the confirmation page on a repeated redirect.
        existing = await orders.find_one({"paypal_order_id": paypal_order_id}, {"_id": 0})
        return {"status": "paid", "order_number": existing["order_number"] if existing else None}
    return {"status": status.lower() if status else "unknown"}


@router.post("/coupons/validate")
async def validate_coupon(body: dict):
    code = (body.get("code") or "").upper()
    subtotal = float(body.get("subtotal", 0))
    if not code:
        raise HTTPException(400, "Code required")
    c = await coupons.find_one({"code": code, "active": True}, {"_id": 0})
    if not c:
        raise HTTPException(404, "Invalid or expired code")
    if subtotal < c.get("min_subtotal", 0):
        raise HTTPException(400, f"Min subtotal ${c['min_subtotal']}")
    discount = round(subtotal * (c["amount"] / 100), 2) if c["discount_type"] == "percent" else min(c["amount"], subtotal)
    return {"code": c["code"], "discount": discount, "description": f"{c['amount']}{'%' if c['discount_type']=='percent' else '$'} off"}
