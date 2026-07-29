"""Backend API tests for CreatorMic Pro."""
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://creator-mic-preview.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

ADMIN_EMAIL = "admin@creatormicpro.com"
ADMIN_PASSWORD = "CreatorMic2026!"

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


def test_admin_stats_unauth(s):
    r = s.get(f"{API}/admin/stats")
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
