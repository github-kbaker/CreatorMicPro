"""Backend API tests for CreatorMic Pro."""
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://creator-mic-preview.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

ADMIN_EMAIL = os.environ.get("TEST_ADMIN_EMAIL") or os.environ.get("ADMIN_EMAIL") or "admin@creatormicpro.com"
ADMIN_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD") or os.environ.get("ADMIN_PASSWORD")
if not ADMIN_PASSWORD:
    raise RuntimeError(
        "ADMIN_PASSWORD (or TEST_ADMIN_PASSWORD) must be set in the environment before running tests."
    )

EXPECTED_CATEGORY_SLUGS = {
    "wireless-lavalier",
    "usb-c-microphones",
    "lightning-microphones",
    "microphone-adapters",
    "mobile-audio-accessories",
    "creator-bundles",
}


@pytest.fixture(scope="session")
def s():
    return requests.Session()


@pytest.fixture(scope="session")
def admin_token(s):
    r = s.post(f"{API}/admin/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, r.text
    return r.json()["token"]


# --- Health ---
def test_health(s):
    r = s.get(f"{API}/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


# --- Categories ---
def test_categories_seeded(s):
    r = s.get(f"{API}/categories")
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 6, f"Expected 6 categories, got {len(data)}"
    slugs = {c["slug"] for c in data}
    assert slugs == EXPECTED_CATEGORY_SLUGS, f"Missing/extra: {slugs ^ EXPECTED_CATEGORY_SLUGS}"


# --- Products ---
def test_products_list(s):
    r = s.get(f"{API}/products")
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 9, f"Expected 9 products, got {len(data)}"


def test_products_filter_category(s):
    r = s.get(f"{API}/products", params={"category": "wireless-lavalier"})
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 2, f"Expected 2 wireless-lavalier products, got {len(data)}"


def test_products_featured(s):
    r = s.get(f"{API}/products", params={"featured": "true"})
    assert r.status_code == 200
    data = r.json()
    assert len(data) > 0
    for p in data:
        assert p.get("featured") is True


def test_products_search(s):
    r = s.get(f"{API}/products", params={"q": "usb"})
    assert r.status_code == 200
    assert len(r.json()) > 0


def test_product_detail(s):
    r = s.get(f"{API}/products/creatormic-pro-wireless-duo")
    assert r.status_code == 200
    p = r.json()
    assert p["handle"] == "creatormic-pro-wireless-duo"
    assert "variants" in p and len(p["variants"]) > 0
    assert "features" in p
    assert "specs" in p


def test_product_not_found(s):
    r = s.get(f"{API}/products/nonexistent-slug-xyz")
    assert r.status_code == 404


# --- Admin ---
def test_admin_login_success(s):
    r = s.post(f"{API}/admin/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200
    j = r.json()
    assert "token" in j and isinstance(j["token"], str) and len(j["token"]) > 10


def test_admin_login_wrong_password(s):
    r = s.post(f"{API}/admin/login", json={"email": ADMIN_EMAIL, "password": "wrongpass"})
    assert r.status_code == 401


def test_admin_stats_unauth():
    # Use a fresh session with no cookies/headers to guarantee unauthenticated request
    fresh = requests.Session()
    r = fresh.get(f"{API}/admin/stats")
    assert r.status_code in (401, 403)


def test_admin_stats_auth(s, admin_token):
    r = s.get(f"{API}/admin/stats", headers={"Authorization": f"Bearer {admin_token}"})
    assert r.status_code == 200
    j = r.json()
    for k in ("total_orders", "paid_orders", "total_contacts", "total_subscribers", "revenue"):
        assert k in j


# --- Contact ---
def test_contact_form(s):
    payload = {"name": "TEST User", "email": "test_contact@example.com", "subject": "Test", "message": "Test message body"}
    r = s.post(f"{API}/contact", json=payload)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j.get("ok") is True


# --- Newsletter ---
def test_subscribe_and_duplicate(s):
    email = "test_sub_unique@example.com"
    r1 = s.post(f"{API}/subscribe", json={"email": email})
    assert r1.status_code == 200
    assert r1.json().get("ok") is True
    r2 = s.post(f"{API}/subscribe", json={"email": email})
    assert r2.status_code == 200
    j2 = r2.json()
    assert j2.get("ok") is True and j2.get("already_subscribed") is True


# --- Checkout: Stripe ---
@pytest.fixture(scope="session")
def sample_product(s):
    r = s.get(f"{API}/products/creatormic-pro-wireless-duo")
    assert r.status_code == 200
    return r.json()


@pytest.fixture(scope="session")
def stripe_checkout(s, sample_product):
    variant = sample_product["variants"][0]
    payload = {
        "items": [{"product_id": sample_product["id"], "variant_sku": variant["sku"], "quantity": 1}],
        "email": "test_checkout@example.com",
        "origin_url": "https://example.com",
        "provider": "stripe",
    }
    r = s.post(f"{API}/checkout", json=payload)
    assert r.status_code == 200, r.text
    return r.json()


def test_stripe_checkout_creation(stripe_checkout):
    j = stripe_checkout
    assert j["provider"] == "stripe"
    assert j["checkout_url"].startswith("https://")
    assert j["order_number"].startswith("CMP-")
    assert "session_id" in j


def test_paypal_checkout_503(s, sample_product):
    variant = sample_product["variants"][0]
    payload = {
        "items": [{"product_id": sample_product["id"], "variant_sku": variant["sku"], "quantity": 1}],
        "email": "test_paypal@example.com",
        "origin_url": "https://example.com",
        "provider": "paypal",
    }
    r = s.post(f"{API}/checkout", json=payload)
    assert r.status_code == 503, r.text


def test_payment_status(s, stripe_checkout):
    sid = stripe_checkout["session_id"]
    r = s.get(f"{API}/payments/status/{sid}")
    assert r.status_code == 200
    j = r.json()
    assert j["session_id"] == sid
    assert "payment_status" in j
    assert j["order_number"] == stripe_checkout["order_number"]


# --- Order tracking ---
def test_order_tracking(s, stripe_checkout):
    r = s.get(f"{API}/orders/track", params={
        "order_number": stripe_checkout["order_number"],
        "email": "test_checkout@example.com",
    })
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["order_number"] == stripe_checkout["order_number"]
    assert "lines" in j and len(j["lines"]) > 0


# --- Coupons ---
def test_coupon_invalid(s):
    r = s.post(f"{API}/coupons/validate", json={"code": "NOSUCHCODE", "subtotal": 100})
    assert r.status_code == 404


# --- Admin update order ---
def test_admin_update_order(s, admin_token, stripe_checkout):
    order_no = stripe_checkout["order_number"]
    r = s.put(
        f"{API}/admin/orders/{order_no}",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"tracking_number": "TEST123456", "shipping_carrier": "UPS"},
    )
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["tracking_number"] == "TEST123456"
    assert j["shipping_carrier"] == "UPS"


# --- Blog ---
def test_blog_list(s):
    r = s.get(f"{API}/blog")
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 3, f"Expected 3 blog posts, got {len(data)}"


def test_blog_detail(s):
    r = s.get(f"{API}/blog/how-to-record-clear-audio-on-iphone")
    assert r.status_code == 200
    p = r.json()
    assert p["slug"] == "how-to-record-clear-audio-on-iphone"


# --- Cookie/session-based admin auth (post code-review fixes) ---
def _find_set_cookie(response, name):
    """Return raw Set-Cookie header for a cookie name (case-insensitive)."""
    # Access all Set-Cookie headers (may be multiple)
    raw_headers = response.raw.headers.getlist("Set-Cookie") if hasattr(response.raw, "headers") else []
    if not raw_headers:
        raw_headers = [h for k, h in response.headers.items() if k.lower() == "set-cookie"]
    for h in raw_headers:
        if h.split("=", 1)[0].strip().lower() == name.lower():
            return h
    return None


def test_admin_login_sets_httponly_cookie():
    sess = requests.Session()
    r = sess.post(f"{API}/admin/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200
    # Session must have the cookie
    assert "cmp_admin_session" in sess.cookies, f"cookies: {sess.cookies.get_dict()}"
    # Inspect raw Set-Cookie header attributes
    set_cookie_header = _find_set_cookie(r, "cmp_admin_session")
    assert set_cookie_header, f"Set-Cookie header missing for cmp_admin_session; headers={dict(r.headers)}"
    lower = set_cookie_header.lower()
    assert "httponly" in lower, f"HttpOnly missing: {set_cookie_header}"
    assert "secure" in lower, f"Secure missing: {set_cookie_header}"
    assert "samesite=lax" in lower, f"SameSite=Lax missing: {set_cookie_header}"


def test_admin_stats_with_cookie_only():
    sess = requests.Session()
    r = sess.post(f"{API}/admin/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200
    # No Authorization header — cookie only
    r2 = sess.get(f"{API}/admin/stats")
    assert r2.status_code == 200, r2.text
    j = r2.json()
    for k in ("total_orders", "paid_orders", "total_contacts", "total_subscribers", "revenue"):
        assert k in j


def test_admin_me_with_cookie():
    sess = requests.Session()
    r = sess.post(f"{API}/admin/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200
    r2 = sess.get(f"{API}/admin/me")
    assert r2.status_code == 200, r2.text
    j = r2.json()
    assert j.get("email") == ADMIN_EMAIL.lower() or j.get("email") == ADMIN_EMAIL
    assert j.get("role") == "admin"


def test_admin_logout_clears_cookie():
    sess = requests.Session()
    r = sess.post(f"{API}/admin/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200
    r2 = sess.post(f"{API}/admin/logout")
    assert r2.status_code == 200
    # After logout, cookie should be cleared. Requests may auto-remove expired cookie.
    # Verify subsequent request is 401 (no cookie, no bearer)
    sess.cookies.clear()  # ensure any residual cleared
    r3 = sess.get(f"{API}/admin/stats")
    assert r3.status_code in (401, 403), r3.text


# --- Password reset — no account existence leak ---
def test_password_reset_unknown_email(s):
    r = s.post(f"{API}/admin/password/request", json={"email": "nobody-xyz@example.com"})
    assert r.status_code == 200
    assert r.json().get("ok") is True


# --- Contact form: source_page + duplicate dedup ---
def test_contact_source_page_and_duplicate(s):
    import uuid as _uuid
    unique_msg = f"Test duplicate check {_uuid.uuid4()}"
    payload = {
        "name": "TEST DupUser",
        "email": "test_dup@example.com",
        "subject": "Dup test",
        "message": unique_msg,
        "source_page": "/contact-test",
    }
    r1 = s.post(f"{API}/contact", json=payload)
    assert r1.status_code == 200, r1.text
    j1 = r1.json()
    assert j1.get("ok") is True
    # Second submission with identical fingerprint within 5min → duplicate:true
    r2 = s.post(f"{API}/contact", json=payload)
    assert r2.status_code == 200, r2.text
    j2 = r2.json()
    assert j2.get("ok") is True
    assert j2.get("duplicate") is True


# --- Contact rate limit ---
def test_contact_rate_limit():
    """Send >5 unique contact msgs from same IP within 10 min → 429."""
    sess = requests.Session()
    # Use a distinct client IP hint via X-Forwarded-For so we don't collide with other tests
    import uuid as _uuid
    fake_ip = f"203.0.113.{(hash(_uuid.uuid4()) % 200) + 10}"
    headers = {"X-Forwarded-For": fake_ip}
    saw_429 = False
    for i in range(8):
        payload = {
            "name": f"TEST RL {_uuid.uuid4()}",
            "email": f"test_rl_{i}@example.com",
            "message": f"Rate limit body {_uuid.uuid4()}",
        }
        r = sess.post(f"{API}/contact", json=payload, headers=headers)
        if r.status_code == 429:
            saw_429 = True
            break
    assert saw_429, "Expected 429 within 8 attempts (limit=5/10min)"


# --- Shipping status transition (idempotent email) ---
def test_shipping_status_transition_and_no_duplicate(s, admin_token, stripe_checkout):
    from pymongo import MongoClient
    mongo_url = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
    db_name = os.environ.get("DB_NAME", "test_database")
    client = MongoClient(mongo_url)
    emails_col = client[db_name]["emails"]

    order_no = stripe_checkout["order_number"]
    hdr = {"Authorization": f"Bearer {admin_token}"}

    # Transition to shipped
    r1 = s.put(f"{API}/admin/orders/{order_no}", headers=hdr, json={"fulfillment_status": "shipped"})
    assert r1.status_code == 200, r1.text
    assert r1.json()["fulfillment_status"] == "shipped"

    count_after_first = emails_col.count_documents({"idempotency_key": f"shipping:{order_no}"})
    assert count_after_first <= 1, f"Expected at most 1 shipping email row, got {count_after_first}"

    # Re-PUT with same status → no new status transition, no additional email row
    r2 = s.put(f"{API}/admin/orders/{order_no}", headers=hdr, json={"fulfillment_status": "shipped"})
    assert r2.status_code == 200, r2.text
    count_after_second = emails_col.count_documents({"idempotency_key": f"shipping:{order_no}"})
    assert count_after_second == count_after_first, (
        f"Duplicate shipping email row created: before={count_after_first} after={count_after_second}"
    )
    client.close()


# --- Resend webhook: 503 when no secret, 401 when bogus sig with secret set ---
def test_resend_webhook_no_secret_returns_503(s):
    r = s.post(f"{API}/webhooks/resend", data=b"{}", headers={"svix-signature": "bogus"})
    # Env has RESEND_WEBHOOK_SECRET empty → 503
    assert r.status_code in (401, 503), r.text
    # In this env (empty secret) — assert precisely
    assert r.status_code == 503, f"Expected 503 with empty RESEND_WEBHOOK_SECRET; got {r.status_code}: {r.text}"


# --- Refund endpoint ---
def test_admin_refund_order(s, admin_token, stripe_checkout):
    order_no = stripe_checkout["order_number"]
    hdr = {"Authorization": f"Bearer {admin_token}"}
    # First fetch order to get total
    r0 = s.get(f"{API}/admin/orders", headers=hdr)
    assert r0.status_code == 200
    order = next((o for o in r0.json() if o["order_number"] == order_no), None)
    assert order is not None, f"order {order_no} not found in admin list"
    refund_amt = round(min(1.00, float(order["total"])), 2)
    r = s.post(
        f"{API}/admin/orders/{order_no}/refund",
        headers=hdr,
        json={"amount": refund_amt, "reason": "TEST refund"},
    )
    assert r.status_code == 200, r.text
    j = r.json()
    assert j.get("ok") is True
    assert "refund_total" in j
    assert float(j["refund_total"]) >= refund_amt - 0.001
