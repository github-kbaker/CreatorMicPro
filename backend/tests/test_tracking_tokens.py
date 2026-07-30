"""Tests for the per-order tracking token feature (task 3)."""
import asyncio
import os
import re
import sys
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://creator-mic-preview.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

ADMIN_EMAIL = os.environ.get("TEST_ADMIN_EMAIL") or os.environ.get("ADMIN_EMAIL") or "admin@creatormicpro.com"
ADMIN_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD") or os.environ.get("ADMIN_PASSWORD")
if not ADMIN_PASSWORD:
    raise RuntimeError("ADMIN_PASSWORD must be set")

sys.path.insert(0, "/app/backend")
import tracking_tokens  # noqa: E402
from pymongo import MongoClient  # noqa: E402

_mongo = MongoClient(os.environ["MONGO_URL"])
_db = _mongo[os.environ["DB_NAME"]]
orders_sync = _db["orders"]
emails_sync = _db["emails"]

# Async collections (motor) — only used for issue_token which requires motor.
from database import orders as orders_coll, emails as emails_coll  # noqa: E402


def _uip():
    """Unique X-Forwarded-For per test so rate limits don't collide."""
    return f"198.51.100.{(hash(uuid.uuid4()) % 240) + 5}"


def _headers(ip=None):
    return {"X-Forwarded-For": ip or _uip()}


# ---------- Module-level unit tests ----------
def test_new_raw_token_shape():
    t = tracking_tokens.new_raw_token()
    # secrets.token_urlsafe(32) → 43 chars, url-safe base64
    assert isinstance(t, str)
    assert len(t) == 43, f"expected 43 chars, got {len(t)}"
    assert re.fullmatch(r"[A-Za-z0-9_\-]+", t), f"non URL-safe chars: {t}"


def test_new_raw_token_high_entropy_uniqueness():
    tokens = {tracking_tokens.new_raw_token() for _ in range(1000)}
    assert len(tokens) == 1000, "collisions found in 1000 samples — bad randomness"


def test_hash_token_sha256():
    t = "abcdefghijklmnopqrst"
    h = tracking_tokens.hash_token(t)
    assert len(h) == 64
    assert re.fullmatch(r"[0-9a-f]{64}", h)


def test_tokens_equal_constant_time():
    a = "a" * 64
    assert tracking_tokens.tokens_equal(a, a) is True
    assert tracking_tokens.tokens_equal(a, "b" * 64) is False


# ---------- Helper: seed a fresh test order directly in Mongo (sync) ----------
def _seed_order_sync(email="tt_test@example.com", with_token=False):
    order_no = "CMP-TEST" + uuid.uuid4().hex[:4].upper()
    doc = {
        "id": order_no,
        "order_number": order_no,
        "email": email,
        "lines": [{
            "product_id": "p1", "product_name": "Test Mic", "variant_sku": "SKU1",
            "variant_name": "Black", "image": "https://x/y.jpg", "unit_price": 99.0,
            "quantity": 1, "line_total": 99.0,
        }],
        "subtotal": 99.0, "shipping_total": 0.0, "tax_total": 0.0,
        "discount_total": 0.0, "total": 99.0, "currency": "usd",
        "payment_status": "paid", "fulfillment_status": "processing",
        "ip": "1.2.3.4", "fingerprint": "fp123",
        "stripe_session_id": f"sess_{uuid.uuid4().hex}",
        "coupon_code": "TESTCOUPON",
        "shipping_address": {"line1": "1 Test St"},
        "billing_address": {"line1": "1 Test St"},
        "notes": "test note",
        "created_at": "2026-01-01T00:00:00+00:00",
        "updated_at": "2026-01-01T00:00:00+00:00",
    }
    raw = None
    if with_token:
        raw = tracking_tokens.new_raw_token()
        doc["tracking_token_hash"] = tracking_tokens.hash_token(raw)
    orders_sync.insert_one(doc)
    return order_no, raw, doc


def _cleanup(order_no):
    orders_sync.delete_one({"order_number": order_no})
    emails_sync.delete_many({"idempotency_key": f"shipping:{order_no}"})


@pytest.fixture(scope="module")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


# ---------- Issue token idempotency ----------
def test_issue_token_idempotent(event_loop):
    order_no, _, _ = _seed_order_sync()
    try:
        raw1 = event_loop.run_until_complete(tracking_tokens.issue_token(orders_coll, order_no))
        raw2 = event_loop.run_until_complete(tracking_tokens.issue_token(orders_coll, order_no))
        assert isinstance(raw1, str) and len(raw1) == 43
        assert raw2 is None, "second call should return None (idempotent)"
        doc = orders_sync.find_one({"order_number": order_no})
        assert doc["tracking_token_hash"] == tracking_tokens.hash_token(raw1)
        raw_appears = any(raw1 == v for v in doc.values() if isinstance(v, str))
        assert not raw_appears, "raw token leaked into DB document!"
    finally:
        _cleanup(order_no)


def test_issue_token_unknown_order(event_loop):
    result = event_loop.run_until_complete(
        tracking_tokens.issue_token(orders_coll, "CMP-DOESNOTEXIST")
    )
    assert result is None


# ---------- /api/orders/track/{token} — happy path & public field allowlist ----------
def test_track_by_token_returns_only_public_fields(event_loop):
    order_no, raw, _ = _seed_order_sync(with_token=True)
    try:
        r = requests.get(f"{API}/orders/track/{raw}", headers=_headers())
        assert r.status_code == 200, r.text
        j = r.json()
        allowed = {"order_number", "email", "payment_status", "fulfillment_status",
                   "tracking_number", "shipping_carrier", "lines", "total", "created_at"}
        assert set(j.keys()) == allowed, f"unexpected keys: {set(j.keys()) - allowed}, missing: {allowed - set(j.keys())}"
        forbidden = {"ip", "fingerprint", "stripe_session_id", "paypal_order_id",
                     "tracking_token_hash", "coupon_code", "discount_total",
                     "shipping_address", "billing_address", "notes", "_id"}
        assert not (forbidden & set(j.keys())), f"leaked forbidden fields: {forbidden & set(j.keys())}"
        assert j["order_number"] == order_no
        # lines are also trimmed
        for line in j["lines"]:
            assert set(line.keys()) <= {"product_name", "variant_name", "quantity", "image", "line_total"}
            assert "supplier_sku" not in line and "cost" not in line and "unit_price" not in line
    finally:
        _cleanup(order_no)


def test_track_by_altered_token_returns_404_generic(event_loop):
    order_no, raw, _ = _seed_order_sync(with_token=True)
    try:
        # Flip one character
        bad = ("A" if raw[0] != "A" else "B") + raw[1:]
        r = requests.get(f"{API}/orders/track/{bad}", headers=_headers())
        assert r.status_code == 404
        assert r.json().get("detail") == "Order not found."
    finally:
        _cleanup(order_no)


def test_track_by_too_short_token_returns_404():
    r = requests.get(f"{API}/orders/track/tooshort", headers=_headers())
    assert r.status_code == 404
    assert r.json().get("detail") == "Order not found."


def test_track_by_too_long_token_returns_404():
    r = requests.get(f"{API}/orders/track/{'a' * 250}", headers=_headers())
    assert r.status_code == 404


def test_cross_order_isolation(event_loop):
    (order_a, raw_a, _) = _seed_order_sync(email="a@example.com", with_token=True)
    (order_b, raw_b, _) = _seed_order_sync(email="b@example.com", with_token=True)
    try:
        assert raw_a != raw_b
        r = requests.get(f"{API}/orders/track/{raw_a}", headers=_headers())
        assert r.status_code == 200
        assert r.json()["order_number"] == order_a
        # Token A must not fetch order B
        r2 = requests.get(f"{API}/orders/track/{raw_b}", headers=_headers())
        assert r2.status_code == 200
        assert r2.json()["order_number"] == order_b
    finally:
        _cleanup(order_a)
        _cleanup(order_b)


# ---------- Rate limits ----------
def test_track_token_rate_limit_30_per_15min():
    ip = _uip()
    saw_429 = False
    for i in range(35):
        r = requests.get(f"{API}/orders/track/{'x' * 43}", headers=_headers(ip))
        if r.status_code == 429:
            saw_429 = True
            break
    assert saw_429, "expected 429 within 35 requests (limit=30/15min)"


def test_track_legacy_rate_limit_10_per_15min():
    ip = _uip()
    saw_429 = False
    for i in range(15):
        r = requests.get(
            f"{API}/orders/track",
            params={"order_number": f"CMP-NOPE{i}", "email": "x@y.com"},
            headers=_headers(ip),
        )
        if r.status_code == 429:
            saw_429 = True
            break
    assert saw_429, "expected 429 within 15 requests on legacy (limit=10/15min)"


# ---------- Legacy endpoint ----------
def test_legacy_track_works_for_untokenized_order(event_loop):
    order_no, _, _ = _seed_order_sync(email="legacy@example.com", with_token=False)
    try:
        r = requests.get(
            f"{API}/orders/track",
            params={"order_number": order_no, "email": "legacy@example.com"},
            headers=_headers(),
        )
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["order_number"] == order_no
        # Same field allowlist as token endpoint
        assert "ip" not in j and "stripe_session_id" not in j and "tracking_token_hash" not in j
    finally:
        _cleanup(order_no)


def test_legacy_track_case_insensitive_email(event_loop):
    order_no, _, _ = _seed_order_sync(email="mixedcase@example.com")
    try:
        r = requests.get(
            f"{API}/orders/track",
            params={"order_number": order_no, "email": "MIXEDcase@Example.com"},
            headers=_headers(),
        )
        assert r.status_code == 200, r.text
        assert r.json()["order_number"] == order_no
    finally:
        _cleanup(order_no)


def test_legacy_track_wrong_email_same_message(event_loop):
    order_no, _, _ = _seed_order_sync(email="right@example.com")
    try:
        # Wrong email
        r_wrong_email = requests.get(
            f"{API}/orders/track",
            params={"order_number": order_no, "email": "wrong@example.com"},
            headers=_headers(),
        )
        # Wrong order number
        r_wrong_no = requests.get(
            f"{API}/orders/track",
            params={"order_number": "CMP-NONEXIST", "email": "right@example.com"},
            headers=_headers(),
        )
        assert r_wrong_email.status_code == 404
        assert r_wrong_no.status_code == 404
        assert r_wrong_email.json() == r_wrong_no.json(), "error message differs — leaks oracle!"
    finally:
        _cleanup(order_no)


# ---------- Confirmation email uses /track/{token} URL ----------
def test_order_confirmation_template_uses_token_url():
    """The order_confirmation() template must accept raw_tracking_token and
    embed /track/{token} into the email body when a token is supplied.
    email_service.dispatch_order_confirmation already passes raw_tracking_token=...
    """
    import email_templates as tpl
    order = {
        "order_number": "CMP-TESTTOK",
        "email": "t@x.com",
        "lines": [{"product_name": "M", "variant_name": "V", "quantity": 1, "line_total": 10.0}],
        "subtotal": 10.0, "shipping_total": 0.0, "discount_total": 0.0, "tax_total": 0.0,
        "total": 10.0, "shipping_address": None, "payment_status": "paid",
        "payment_provider": "stripe",
    }
    raw = "A" * 43
    # This should NOT raise TypeError — currently it does because the signature
    # is `order_confirmation(order)` with no raw_tracking_token kwarg.
    result = tpl.order_confirmation(order, raw_tracking_token=raw)
    assert f"/track/{raw}" in result["html"] or f"/track/{raw}" in result["text"], (
        "confirmation email must include /track/{token} URL when token supplied"
    )


# ---------- Shipping transition issues token & dispatches shipping email ----------
@pytest.fixture(scope="module")
def admin_session():
    s = requests.Session()
    r = s.post(f"{API}/admin/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200
    return s


def test_shipping_transition_issues_token_and_dispatches_email(event_loop, admin_session):
    order_no, _, _ = _seed_order_sync(email="ship@example.com", with_token=False)
    try:
        # Precondition: no token yet
        doc = orders_sync.find_one({"order_number": order_no})
        assert "tracking_token_hash" not in doc

        r = admin_session.put(
            f"{API}/admin/orders/{order_no}",
            json={"fulfillment_status": "shipped"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["fulfillment_status"] == "shipped"

        # Token should now exist on the order
        doc2 = orders_sync.find_one({"order_number": order_no})
        assert doc2.get("tracking_token_hash"), "shipping transition must issue a tracking token"
        assert len(doc2["tracking_token_hash"]) == 64

        # Shipping email row should exist (status = skipped_no_key since RESEND_API_KEY unset)
        email_row = emails_sync.find_one({"idempotency_key": f"shipping:{order_no}"})
        assert email_row is not None, "no email row for shipping confirmation"
        assert email_row.get("status") in ("skipped_no_key", "sent", "failed")
    finally:
        _cleanup(order_no)
        
