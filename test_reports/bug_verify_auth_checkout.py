#!/usr/bin/env python3
"""Focused bug verification for JWT payload handling and secure order numbers."""
from __future__ import annotations

import base64
import collections
import concurrent.futures
import hashlib
import hmac
import json
import math
import os
import re
import time
from pathlib import Path

import jwt
import requests


BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://creator-mic-preview.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN_EMAIL = os.environ.get("TEST_ADMIN_EMAIL") or os.environ.get("ADMIN_EMAIL") or "admin@creatormicpro.com"
ADMIN_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD") or os.environ.get("ADMIN_PASSWORD")
JWT_SECRET = os.environ.get("JWT_SECRET")

RESULTS: list[dict] = []


def record(name: str, passed: bool, details: dict | str | None = None) -> None:
    RESULTS.append({"name": name, "passed": passed, "details": details})
    status = "PASS" if passed else "FAIL"
    print(f"[{status}] {name}: {details}")


def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def encode_arbitrary_jwt(payload) -> str:
    """Build a valid HS256 JWT for non-dict JSON payloads."""
    header = {"alg": "HS256", "typ": "JWT"}
    signing_input = ".".join(
        [
            b64url(json.dumps(header, separators=(",", ":")).encode()),
            b64url(json.dumps(payload, separators=(",", ":")).encode()),
        ]
    )
    sig = hmac.new(JWT_SECRET.encode(), signing_input.encode(), hashlib.sha256).digest()
    return f"{signing_input}.{b64url(sig)}"


def assert_status(name: str, response: requests.Response, expected: set[int]) -> None:
    body = response.text[:500]
    record(name, response.status_code in expected, {"status": response.status_code, "expected": sorted(expected), "body": body})


def checkout_one(index: int, product_id: str, variant_sku: str) -> dict:
    payload = {
        "items": [{"product_id": product_id, "variant_sku": variant_sku, "quantity": 1}],
        "email": f"bugverify-order-{int(time.time())}-{index}@example.com",
        "origin_url": "https://example.com",
        "provider": "stripe",
    }
    r = requests.post(f"{API}/checkout", json=payload, timeout=45)
    try:
        body = r.json()
    except Exception:
        body = r.text[:500]
    return {"index": index, "status": r.status_code, "body": body}


def shannon_total_entropy_bits(order_numbers: list[str]) -> float:
    chars = "".join(n.split("CMP-", 1)[1] for n in order_numbers)
    total = len(chars)
    counts = collections.Counter(chars)
    per_char = -sum((count / total) * math.log2(count / total) for count in counts.values())
    return per_char * total


def main() -> int:
    if not ADMIN_PASSWORD:
        record("environment ADMIN_PASSWORD present", False, "ADMIN_PASSWORD/TEST_ADMIN_PASSWORD missing")
        return 2
    if not JWT_SECRET:
        record("environment JWT_SECRET present", False, "JWT_SECRET missing")
        return 2
    record("environment loaded", True, {"base_url": BASE_URL, "admin_email": ADMIN_EMAIL})

    health = requests.get(f"{API}/health", timeout=20)
    assert_status("backend health", health, {200})

    fresh = requests.Session()
    no_token = fresh.get(f"{API}/admin/stats", timeout=20)
    assert_status("admin stats no token returns 401", no_token, {401})

    login_session = requests.Session()
    login = login_session.post(f"{API}/admin/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=20)
    record(
        "admin login returns token and cookie",
        login.status_code == 200 and "cmp_admin_session" in login_session.cookies,
        {"status": login.status_code, "cookie_present": "cmp_admin_session" in login_session.cookies},
    )
    token = login.json().get("token") if login.status_code == 200 else None
    record("admin login response contains bearer token", bool(token), {"token_present": bool(token)})

    if token:
        bearer_stats = requests.get(f"{API}/admin/stats", headers={"Authorization": f"Bearer {token}"}, timeout=20)
        assert_status("admin stats happy path with Bearer", bearer_stats, {200})

    cookie_stats = login_session.get(f"{API}/admin/stats", timeout=20)
    assert_status("admin stats happy path with httpOnly cookie", cookie_stats, {200})

    exp = int(time.time()) + 3600
    wrong_role = jwt.encode({"sub": "qa@example.com", "role": "customer", "exp": exp}, JWT_SECRET, algorithm="HS256")
    wrong_role_stats = requests.get(f"{API}/admin/stats", headers={"Authorization": f"Bearer {wrong_role}"}, timeout=20)
    assert_status("admin stats wrong role returns 403", wrong_role_stats, {403})

    missing_role = jwt.encode({"sub": "qa@example.com", "exp": exp}, JWT_SECRET, algorithm="HS256")
    missing_role_stats = requests.get(f"{API}/admin/stats", headers={"Authorization": f"Bearer {missing_role}"}, timeout=20)
    assert_status("admin stats missing role returns 403", missing_role_stats, {403})

    scalar_token = encode_arbitrary_jwt("just_a_string")
    scalar_stats = requests.get(f"{API}/admin/stats", headers={"Authorization": f"Bearer {scalar_token}"}, timeout=20)
    record(
        "admin stats scalar JWT payload does not 500",
        scalar_stats.status_code in {401, 403},
        {"status": scalar_stats.status_code, "body": scalar_stats.text[:500]},
    )

    list_token = encode_arbitrary_jwt(["not", "a", "dict"])
    list_stats = requests.get(f"{API}/admin/stats", headers={"Authorization": f"Bearer {list_token}"}, timeout=20)
    record(
        "admin stats list JWT payload does not 500",
        list_stats.status_code in {401, 403},
        {"status": list_stats.status_code, "body": list_stats.text[:500]},
    )

    product = requests.get(f"{API}/products/creatormic-pro-wireless-duo", timeout=20)
    assert_status("sample product available for checkout", product, {200})
    order_numbers: list[str] = []
    checkout_errors: list[dict] = []
    if product.status_code == 200:
        p = product.json()
        variant = p["variants"][0]
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            futures = [executor.submit(checkout_one, i, p["id"], variant["sku"]) for i in range(200)]
            for fut in concurrent.futures.as_completed(futures):
                result = fut.result()
                if result["status"] == 200 and isinstance(result["body"], dict) and result["body"].get("order_number"):
                    order_numbers.append(result["body"]["order_number"])
                else:
                    checkout_errors.append(result)

    record(
        "created 200 Stripe checkout sessions",
        len(order_numbers) == 200 and not checkout_errors,
        {"created": len(order_numbers), "errors": checkout_errors[:5]},
    )
    if order_numbers:
        regex = re.compile(r"^CMP-[A-Z0-9]{8}$")
        all_match = all(regex.fullmatch(n) for n in order_numbers)
        all_unique = len(set(order_numbers)) == len(order_numbers)
        entropy_bits = shannon_total_entropy_bits(order_numbers)
        record("order numbers all match CMP-[A-Z0-9]{8}", all_match, {"sample": order_numbers[:10]})
        record("order numbers all unique", all_unique, {"unique": len(set(order_numbers)), "total": len(order_numbers)})
        record("order suffix character entropy >= 30 bits", entropy_bits >= 30.0, {"entropy_bits": round(entropy_bits, 2)})

    source = Path("/app/backend/routes_checkout.py").read_text()
    record("routes_checkout.py does not import random", "import random" not in source, None)
    record("routes_checkout.py uses secrets.choice", "secrets.choice" in source, None)

    passed = all(item["passed"] for item in RESULTS)
    output = {"passed": passed, "results": RESULTS, "order_numbers_sample": order_numbers[:20], "order_number_count": len(order_numbers)}
    Path("/app/test_reports/bug_verify_auth_checkout_raw.json").write_text(json.dumps(output, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())