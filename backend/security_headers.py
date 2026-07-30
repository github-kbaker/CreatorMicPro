"""Production security headers middleware.

Applied to every HTTP response. Values were chosen to be safe defaults for an
e-commerce SPA that renders on the server as static HTML + client-side React,
uses Stripe hosted checkout, and never embeds itself in third-party iframes.
"""
from __future__ import annotations

import os

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response


# CSP — permissive enough for the SPA + Stripe + Google Fonts + Unsplash images,
# strict enough to block inline scripts from arbitrary origins. If you add new
# origins (e.g. Segment, PostHog, a different image CDN) extend the directives.
_CSP = (
    "default-src 'self'; "
    "script-src 'self' https://js.stripe.com; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://api.fontshare.com; "
    "font-src 'self' https://fonts.gstatic.com https://api.fontshare.com data:; "
    "img-src 'self' data: https:; "
    "connect-src 'self' https:; "
    "frame-src https://js.stripe.com https://checkout.stripe.com https://www.paypal.com; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self' https://checkout.stripe.com https://www.paypal.com"
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response: Response = await call_next(request)
        headers = response.headers
        # HSTS — one year, include sub-domains, safe because the site is HTTPS-only.
        headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        headers.setdefault("X-Content-Type-Options", "nosniff")
        headers.setdefault("X-Frame-Options", "DENY")
        headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), interest-cohort=()")
        # Only set a CSP on HTML responses so /api/* JSON isn't affected.
        content_type = headers.get("content-type", "")
        if content_type.startswith("text/html") and os.environ.get("DISABLE_CSP") != "1":
            headers.setdefault("Content-Security-Policy", _CSP)
        return response
