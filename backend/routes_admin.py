"""Admin auth + operations + password reset."""
import hashlib
import logging
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from auth import (
    SESSION_COOKIE,
    SESSION_MAX_AGE,
    create_token,
    hash_password,
    require_admin,
    verify_password,
)
from database import admins, contacts, orders, password_reset_tokens, subscribers
from email_service import (
    dispatch_password_reset,
    dispatch_refund,
    dispatch_shipping_confirmation,
    dispatch_status_update,
)
from models import (
    AdminLoginIn,
    OrderUpdateIn,
    PasswordResetConfirmIn,
    PasswordResetRequestIn,
    RefundIn,
)
from rate_limit import check as rate_check
import tracking_tokens

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/admin")


PASSWORD_RESET_EXPIRES_MINUTES = 30


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _client_ip(req: Request) -> str:
    xf = req.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return xf or (req.client.host if req.client else "unknown")


# --------------------------------------------------------------------------- #
# Login / Session
# --------------------------------------------------------------------------- #
@router.post("/login")
async def admin_login(payload: AdminLoginIn, request: Request, response: Response):
    ip = _client_ip(request)
    if not rate_check("admin_login", ip, limit=10, window_seconds=300):
        raise HTTPException(429, "Too many attempts. Try again in a few minutes.")

    user = await admins.find_one({"email": payload.email.lower()}) or await admins.find_one({"email": payload.email})
    if not user or not verify_password(payload.password, user["password_hash"]):
        # audit log without secrets
        logger.info("Admin login FAILED for %s from %s", payload.email, ip)
        raise HTTPException(401, "Invalid credentials")
    logger.info("Admin login OK for %s from %s", user["email"], ip)
    token = create_token(user["email"])
    # httpOnly cookie is the primary session transport for the browser SPA.
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        secure=True,
        samesite="lax",
        path="/",
    )
    # We also return the token in the body for backward compatibility with
    # server-to-server tests and CLI callers that use the Bearer header.
    return {"token": token, "email": user["email"]}


@router.post("/logout")
async def admin_logout(response: Response):
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
async def admin_me(admin=Depends(require_admin)):
    return {"email": admin["sub"], "role": admin.get("role")}


# --------------------------------------------------------------------------- #
# Password reset — public endpoints under /api/admin/*
# --------------------------------------------------------------------------- #
@router.post("/password/request")
async def request_password_reset(payload: PasswordResetRequestIn, request: Request):
    ip = _client_ip(request)
    if not rate_check("pwd_reset_req", ip, limit=5, window_seconds=3600):
        # Generic response — do not reveal rate limit reason
        return {"ok": True}

    email = payload.email.lower()
    user = await admins.find_one({"email": email})
    if user:
        # Invalidate previous outstanding tokens for this user
        await password_reset_tokens.update_many(
            {"admin_email": email, "used_at": None},
            {"$set": {"used_at": _now_iso(), "revoked": True}},
        )

        raw_token = secrets.token_urlsafe(48)
        token_hash = _hash_token(raw_token)
        request_id = str(uuid.uuid4())
        await password_reset_tokens.insert_one(
            {
                "id": request_id,
                "admin_email": email,
                "token_hash": token_hash,
                "created_at": _now_iso(),
                "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=PASSWORD_RESET_EXPIRES_MINUTES)).isoformat(),
                "used_at": None,
                "ip": ip,
            }
        )
        base = os.environ.get("PUBLIC_SITE_URL", "https://creatormicpro.com").rstrip("/")
        reset_url = f"{base}/admin/reset-password?token={raw_token}"
        try:
            await dispatch_password_reset(
                email=email,
                reset_url=reset_url,
                expires_minutes=PASSWORD_RESET_EXPIRES_MINUTES,
                request_id=request_id,
            )
        except Exception:  # noqa: BLE001
            logger.exception("Password reset email dispatch failed for %s", email)
        logger.info("Password reset requested for %s (request_id=%s)", email, request_id)
    else:
        logger.info("Password reset requested for UNKNOWN account from %s", ip)

    # Generic response — do not leak account existence
    return {"ok": True}


@router.post("/password/confirm")
async def confirm_password_reset(payload: PasswordResetConfirmIn, request: Request):
    ip = _client_ip(request)
    if not rate_check("pwd_reset_confirm", ip, limit=10, window_seconds=600):
        raise HTTPException(429, "Too many attempts. Try again shortly.")

    token_hash = _hash_token(payload.token)
    record = await password_reset_tokens.find_one({"token_hash": token_hash})
    if not record or record.get("used_at") or record.get("revoked"):
        raise HTTPException(400, "Reset link is invalid or has already been used.")
    if record["expires_at"] < _now_iso():
        raise HTTPException(400, "Reset link has expired. Please request a new one.")

    email = record["admin_email"]
    new_hash = hash_password(payload.new_password)
    await admins.update_one({"email": email}, {"$set": {"password_hash": new_hash, "password_updated_at": _now_iso()}})
    # Single-use: mark used
    await password_reset_tokens.update_one({"_id": record["_id"]}, {"$set": {"used_at": _now_iso()}})
    # Invalidate any sibling tokens for the same user
    await password_reset_tokens.update_many(
        {"admin_email": email, "used_at": None},
        {"$set": {"used_at": _now_iso(), "revoked": True}},
    )
    logger.info("Password reset COMPLETE for %s from %s", email, ip)
    return {"ok": True}


# --------------------------------------------------------------------------- #
# Stats / lists (protected)
# --------------------------------------------------------------------------- #
@router.get("/stats")
async def admin_stats(_=Depends(require_admin)):
    total_orders = await orders.count_documents({})
    paid_orders = await orders.count_documents({"payment_status": "paid"})
    total_contacts = await contacts.count_documents({})
    total_subs = await subscribers.count_documents({})

    pipe = [
        {"$match": {"payment_status": "paid"}},
        {"$group": {"_id": None, "revenue": {"$sum": "$total"}}},
    ]
    revenue = 0.0
    async for r in orders.aggregate(pipe):
        revenue = float(r.get("revenue") or 0)

    return {
        "total_orders": total_orders,
        "paid_orders": paid_orders,
        "total_contacts": total_contacts,
        "total_subscribers": total_subs,
        "revenue": round(revenue, 2),
    }


@router.get("/orders")
async def admin_orders(_=Depends(require_admin)):
    docs = await orders.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return docs


@router.put("/orders/{order_number}")
async def admin_update_order(order_number: str, payload: OrderUpdateIn, _=Depends(require_admin)):
    existing = await orders.find_one({"order_number": order_number}, {"_id": 0})
    if not existing:
        raise HTTPException(404, "Order not found")

    update = {k: v for k, v in payload.model_dump().items() if v is not None}
    update["updated_at"] = _now_iso()
    updated = await orders.find_one_and_update(
        {"order_number": order_number},
        {"$set": update},
        return_document=True,
        projection={"_id": 0},
    )

    # Fire status-transition emails only when the value actually changes.
    old_status = existing.get("fulfillment_status")
    new_status = updated.get("fulfillment_status")
    try:
        if new_status and new_status != old_status:
            if new_status == "shipped":
                # Ensure a tracking token exists so the shipping email links
                # to the secure /track/{token} URL. `issue_token` is a no-op
                # when the order already has a token.
                raw_token = await tracking_tokens.issue_token(orders, order_number)
                await dispatch_shipping_confirmation(updated, raw_token=raw_token)
            else:
                await dispatch_status_update(updated, new_status)
    except Exception:  # noqa: BLE001
        logger.exception("Status email dispatch failed for order %s", order_number)

    return updated


@router.post("/orders/{order_number}/refund")
async def admin_refund_order(order_number: str, payload: RefundIn, _=Depends(require_admin)):
    order = await orders.find_one({"order_number": order_number}, {"_id": 0})
    if not order:
        raise HTTPException(404, "Order not found")
    if payload.amount <= 0 or payload.amount > order["total"]:
        raise HTTPException(400, "Refund amount out of range")

    now = _now_iso()
    prior = float(order.get("refund_total") or 0)
    total_refunded = round(prior + payload.amount, 2)
    fully = total_refunded >= float(order["total"]) - 0.01
    await orders.update_one(
        {"order_number": order_number},
        {
            "$set": {
                "payment_status": "refunded" if fully else order.get("payment_status", "paid"),
                "refund_total": total_refunded,
                "last_refund_reason": payload.reason,
                "last_refund_at": now,
                "updated_at": now,
            }
        },
    )
    updated = await orders.find_one({"order_number": order_number}, {"_id": 0})
    try:
        await dispatch_refund(updated, payload.amount, payload.reason)
    except Exception:  # noqa: BLE001
        logger.exception("Refund email dispatch failed for order %s", order_number)
    return {"ok": True, "refund_total": total_refunded, "fully_refunded": fully}


@router.get("/contacts")
async def admin_contacts(_=Depends(require_admin)):
    docs = await contacts.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return docs


@router.get("/subscribers")
async def admin_subscribers(_=Depends(require_admin)):
    docs = await subscribers.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)
    return docs
