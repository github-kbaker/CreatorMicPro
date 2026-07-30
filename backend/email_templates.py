"""Responsive HTML + plain-text email templates for CreatorMic Pro.

Every template returns a dict: {subject, html, text, tags}.
All application links are built from PUBLIC_SITE_URL.
User-supplied content is escaped with html.escape() by callers before it is
substituted into HTML sections. Plain-text sections are safe as-is.
"""
from __future__ import annotations

import html
import os
from datetime import datetime, timezone
from typing import Iterable

SUPPORT_EMAIL = os.environ.get("BUSINESS_SUPPORT_EMAIL", "support@creatormicpro.com")
ORDER_EMAIL = os.environ.get("ORDER_NOTIFICATION_EMAIL", "orders@creatormicpro.com")


def site_url(path: str = "/") -> str:
    base = os.environ.get("PUBLIC_SITE_URL", "https://creatormicpro.com").rstrip("/")
    if not path.startswith("/"):
        path = "/" + path
    return base + path


# --------------------------------------------------------------------------- #
# Shared shell
# --------------------------------------------------------------------------- #
_BASE_STYLES = """
body{margin:0;background:#F5F5F7;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Manrope',Arial,sans-serif;color:#1D1D1F;-webkit-font-smoothing:antialiased}
.wrap{max-width:600px;margin:0 auto;padding:32px 16px}
.card{background:#FFFFFF;border-radius:20px;padding:32px;border:1px solid #E5E5EA}
h1{font-size:24px;letter-spacing:-0.02em;margin:0 0 12px;color:#1D1D1F}
h2{font-size:16px;font-weight:700;margin:24px 0 8px;color:#1D1D1F}
p{line-height:1.55;color:#1D1D1F;margin:0 0 12px;font-size:15px}
.muted{color:#86868B;font-size:13px}
.btn{display:inline-block;background:#0066FF;color:#FFFFFF !important;text-decoration:none;padding:14px 24px;border-radius:999px;font-weight:600;font-size:15px}
.divider{border:none;border-top:1px solid #E5E5EA;margin:24px 0}
.tbl{width:100%;border-collapse:collapse;font-size:14px}
.tbl td{padding:10px 0;border-bottom:1px solid #E5E5EA;vertical-align:top}
.tbl td.right{text-align:right;white-space:nowrap}
.badge{display:inline-block;padding:4px 10px;border-radius:999px;font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:0.08em;background:#E8F0FF;color:#0066FF}
.brand{display:flex;align-items:center;gap:8px;margin-bottom:16px}
.brand-dot{width:24px;height:24px;background:#0066FF;border-radius:999px;color:#FFF;font-weight:900;display:inline-block;text-align:center;line-height:24px;font-size:11px}
.brand-name{font-weight:700;color:#1D1D1F;font-size:14px}
.footer{margin-top:24px;padding:0 8px;text-align:center;color:#86868B;font-size:12px;line-height:1.6}
.footer a{color:#0066FF;text-decoration:none}
""".strip()


def _shell(title: str, body_html: str, preheader: str = "") -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<meta name="color-scheme" content="light"/>
<title>{html.escape(title)}</title>
<style>{_BASE_STYLES}</style>
</head>
<body>
<span style="display:none;visibility:hidden;opacity:0;color:transparent;height:0;width:0;overflow:hidden">{html.escape(preheader)}</span>
<div class="wrap">
  <div class="brand">
    <span class="brand-dot">C</span>
    <span class="brand-name">CreatorMic Pro</span>
  </div>
  <div class="card">
    {body_html}
  </div>
  <div class="footer">
    <p style="margin:0 0 4px"><strong>CreatorMic Pro</strong> · Operated by CLSX LLC</p>
    <p style="margin:0"><a href="mailto:{SUPPORT_EMAIL}">{SUPPORT_EMAIL}</a> · <a href="{site_url('/')}">creatormicpro.com</a></p>
  </div>
</div>
</body>
</html>"""


def _text_footer() -> str:
    return (
        "\n\n--\n"
        "CreatorMic Pro · Operated by CLSX LLC\n"
        f"{SUPPORT_EMAIL}\n"
        f"{site_url('/')}\n"
    )


# --------------------------------------------------------------------------- #
# 1. Customer contact acknowledgment
# --------------------------------------------------------------------------- #
def contact_acknowledgment(name: str, subject: str | None, message: str) -> dict:
    safe_name = html.escape(name or "there")
    safe_subject = html.escape(subject or "your message")
    safe_message = html.escape(message).replace("\n", "<br/>")
    body = f"""
      <span class="badge">Support</span>
      <h1 style="margin-top:12px">Thanks, {safe_name} — we got your message.</h1>
      <p>A real human on the CreatorMic Pro team will get back to you within 24 hours (usually much sooner). Here is a copy of what you sent so you have it on record:</p>
      <hr class="divider"/>
      <p class="muted">Subject: {safe_subject}</p>
      <p style="background:#F5F5F7;padding:14px 16px;border-radius:12px">{safe_message}</p>
      <hr class="divider"/>
      <p>In the meantime, feel free to browse our <a href="{site_url('/faq')}">FAQ</a> or check the <a href="{site_url('/support')}">Support hub</a>.</p>
      <p style="margin-top:24px"><a href="{site_url('/shop')}" class="btn">Shop CreatorMic Pro</a></p>
    """
    text = (
        f"Hi {name or 'there'},\n\n"
        "Thanks for reaching out to CreatorMic Pro. A real human on our team will reply within 24 hours.\n\n"
        f"Subject: {subject or '(none)'}\n\n"
        f"Your message:\n{message}\n\n"
        f"FAQ:     {site_url('/faq')}\n"
        f"Support: {site_url('/support')}\n"
        + _text_footer()
    )
    return {
        "subject": "We got your message — CreatorMic Pro Support",
        "html": _shell("We got your message", body, preheader="We received your message and will reply within 24 hours."),
        "text": text,
        "tags": [{"name": "type", "value": "contact_ack"}],
    }


# --------------------------------------------------------------------------- #
# 2. Internal contact alert
# --------------------------------------------------------------------------- #
def contact_alert(name: str, email: str, subject: str | None, message: str, source_page: str | None, submitted_at: str) -> dict:
    safe = {k: html.escape(v or "") for k, v in {"name": name, "email": email, "subject": subject, "message": message, "source_page": source_page}.items()}
    body = f"""
      <span class="badge">New contact</span>
      <h1 style="margin-top:12px">New contact message</h1>
      <table class="tbl">
        <tr><td class="muted">From</td><td><strong>{safe['name']}</strong> &lt;{safe['email']}&gt;</td></tr>
        <tr><td class="muted">Subject</td><td>{safe['subject'] or '(none)'}</td></tr>
        <tr><td class="muted">Source page</td><td>{safe['source_page'] or '(unknown)'}</td></tr>
        <tr><td class="muted">Submitted</td><td>{html.escape(submitted_at)}</td></tr>
      </table>
      <hr class="divider"/>
      <h2>Message</h2>
      <p style="background:#F5F5F7;padding:14px 16px;border-radius:12px;white-space:pre-wrap">{safe['message']}</p>
      <p class="muted" style="margin-top:16px">Reply directly to this email — the customer address is set as Reply-To.</p>
    """
    text = (
        f"New contact message\n"
        f"From: {name} <{email}>\n"
        f"Subject: {subject or '(none)'}\n"
        f"Source page: {source_page or '(unknown)'}\n"
        f"Submitted: {submitted_at}\n\n"
        f"Message:\n{message}\n"
        + _text_footer()
    )
    return {
        "subject": f"[Contact] {subject or name}",
        "html": _shell("New contact message", body, preheader=f"{name} — {subject or 'no subject'}"),
        "text": text,
        "tags": [{"name": "type", "value": "contact_alert"}],
    }


# --------------------------------------------------------------------------- #
# Line-item table helper
# --------------------------------------------------------------------------- #
def _lines_html(lines: Iterable[dict]) -> str:
    rows = []
    for l in lines:
        rows.append(
            f'<tr><td>{html.escape(l["product_name"])}<br/>'
            f'<span class="muted">{html.escape(l["variant_name"])} × {int(l["quantity"])}</span></td>'
            f'<td class="right">${float(l["line_total"]):.2f}</td></tr>'
        )
    return f'<table class="tbl">{"".join(rows)}</table>'


def _lines_text(lines: Iterable[dict]) -> str:
    return "\n".join(f"- {l['product_name']} ({l['variant_name']}) × {int(l['quantity'])}  ${float(l['line_total']):.2f}" for l in lines)


def _addr_lines(a: dict | None) -> str:
    if not a:
        return "(not provided)"
    parts = [a.get("full_name"), a.get("line1"), a.get("line2"), f"{a.get('city','')}, {a.get('state','')} {a.get('postal_code','')}", a.get("country")]
    return "<br/>".join(html.escape(str(p)) for p in parts if p)


# --------------------------------------------------------------------------- #
# 3. Customer order confirmation
# --------------------------------------------------------------------------- #
def order_confirmation(order: dict, raw_tracking_token: str | None = None) -> dict:
    if raw_tracking_token:
        track_url = site_url(f"/track/{raw_tracking_token}")
    else:
        track_url = site_url("/track")
    body = f"""
      <span class="badge">Order confirmed</span>
      <h1 style="margin-top:12px">Thanks for your order.</h1>
      <p>We received your payment and will start prepping your gear right away. You’ll get another email with tracking as soon as it ships.</p>
      <hr class="divider"/>
      <p class="muted">Order</p>
      <p style="font-size:18px;font-weight:700;margin:0">#{html.escape(order['order_number'])}</p>
      <hr class="divider"/>
      <h2>Items</h2>
      {_lines_html(order['lines'])}
      <table class="tbl" style="margin-top:8px">
        <tr><td class="muted">Subtotal</td><td class="right">${float(order['subtotal']):.2f}</td></tr>
        <tr><td class="muted">Shipping</td><td class="right">{'Free' if float(order.get('shipping_total') or 0) == 0 else f"${float(order['shipping_total']):.2f}"}</td></tr>
        {'<tr><td class="muted">Discount</td><td class="right">-$' + f"{float(order['discount_total']):.2f}" + '</td></tr>' if float(order.get('discount_total') or 0) > 0 else ''}
        {'<tr><td class="muted">Tax</td><td class="right">$' + f"{float(order['tax_total']):.2f}" + '</td></tr>' if float(order.get('tax_total') or 0) > 0 else ''}
        <tr><td><strong>Total</strong></td><td class="right"><strong>${float(order['total']):.2f}</strong></td></tr>
      </table>
      <hr class="divider"/>
      <h2>Shipping to</h2>
      <p>{_addr_lines(order.get('shipping_address'))}</p>
      <p style="margin-top:20px"><a href="{track_url}" class="btn">Track my order</a></p>
      <p class="muted" style="margin-top:16px">Payment: {html.escape(order.get('payment_status','paid'))} via {html.escape(order.get('payment_provider','stripe'))}</p>
    """
    text = (
        f"Order confirmed — #{order['order_number']}\n\n"
        "Thanks for your order. We received your payment.\n\n"
        f"Items:\n{_lines_text(order['lines'])}\n\n"
        f"Subtotal: ${float(order['subtotal']):.2f}\n"
        f"Shipping: ${float(order.get('shipping_total') or 0):.2f}\n"
        f"Total:    ${float(order['total']):.2f}\n\n"
        f"Track your order: {track_url}\n"
        f"Payment: {order.get('payment_status','paid')} via {order.get('payment_provider','stripe')}\n"
        + _text_footer()
    )
    return {
        "subject": f"Your CreatorMic Pro order #{order['order_number']}",
        "html": _shell("Order confirmed", body, preheader=f"Order #{order['order_number']} confirmed — ${float(order['total']):.2f}"),
        "text": text,
        "tags": [{"name": "type", "value": "order_confirmation"}, {"name": "order", "value": order["order_number"]}],
    }


# --------------------------------------------------------------------------- #
# 4. Internal new-order alert
# --------------------------------------------------------------------------- #
def internal_order_alert(order: dict) -> dict:
    body = f"""
      <span class="badge">New order</span>
      <h1 style="margin-top:12px">Order #{html.escape(order['order_number'])} — ${float(order['total']):.2f}</h1>
      <p class="muted">Buyer: {html.escape(order['email'])} · Payment: {html.escape(order.get('payment_status',''))} via {html.escape(order.get('payment_provider',''))}</p>
      <hr class="divider"/>
      <h2>Items</h2>
      {_lines_html(order['lines'])}
      <hr class="divider"/>
      <h2>Ship to</h2>
      <p>{_addr_lines(order.get('shipping_address'))}</p>
      <p style="margin-top:16px"><a href="{site_url('/admin')}" class="btn">Open admin</a></p>
    """
    text = (
        f"New paid order #{order['order_number']} — ${float(order['total']):.2f}\n"
        f"Buyer: {order['email']}\n"
        f"Payment: {order.get('payment_status')} via {order.get('payment_provider')}\n\n"
        f"Items:\n{_lines_text(order['lines'])}\n\n"
        f"Admin: {site_url('/admin')}\n"
        + _text_footer()
    )
    return {
        "subject": f"[Order] #{order['order_number']} — ${float(order['total']):.2f}",
        "html": _shell("New order", body),
        "text": text,
        "tags": [{"name": "type", "value": "internal_order_alert"}, {"name": "order", "value": order["order_number"]}],
    }


# --------------------------------------------------------------------------- #
# 5. Shipping confirmation
# --------------------------------------------------------------------------- #
_CARRIER_TRACKING = {
    "usps": "https://tools.usps.com/go/TrackConfirmAction?tLabels={t}",
    "ups": "https://www.ups.com/track?tracknum={t}",
    "fedex": "https://www.fedex.com/fedextrack/?trknbr={t}",
    "dhl": "https://www.dhl.com/en/express/tracking.html?AWB={t}",
}


def _carrier_url(carrier: str | None, tracking: str | None) -> str | None:
    if not carrier or not tracking:
        return None
    tmpl = _CARRIER_TRACKING.get(carrier.strip().lower())
    return tmpl.format(t=tracking) if tmpl else None


def shipping_confirmation(order: dict, shipped_at: str, raw_tracking_token: str | None = None) -> dict:
    carrier = order.get("shipping_carrier") or "Carrier"
    tracking = order.get("tracking_number") or ""
    carrier_url = _carrier_url(order.get("shipping_carrier"), tracking)
    if carrier_url:
        track_link = carrier_url
    elif raw_tracking_token:
        track_link = site_url(f"/track/{raw_tracking_token}")
    else:
        track_link = site_url("/track")
    body = f"""
      <span class="badge">Shipped</span>
      <h1 style="margin-top:12px">Your order is on the way.</h1>
      <p>Great news — your CreatorMic Pro order shipped on <strong>{html.escape(shipped_at)}</strong>.</p>
      <hr class="divider"/>
      <table class="tbl">
        <tr><td class="muted">Order</td><td><strong>#{html.escape(order['order_number'])}</strong></td></tr>
        <tr><td class="muted">Carrier</td><td>{html.escape(carrier)}</td></tr>
        <tr><td class="muted">Tracking #</td><td style="font-family:ui-monospace,'JetBrains Mono',monospace">{html.escape(tracking)}</td></tr>
      </table>
      <p style="margin-top:20px"><a href="{track_link}" class="btn">Track my package</a></p>
      <p class="muted" style="margin-top:16px">Questions about delivery? Reach us at <a href="mailto:{SUPPORT_EMAIL}">{SUPPORT_EMAIL}</a>.</p>
    """
    text = (
        f"Your order has shipped!\n\n"
        f"Order:    #{order['order_number']}\n"
        f"Carrier:  {carrier}\n"
        f"Tracking: {tracking}\n"
        f"Shipped:  {shipped_at}\n\n"
        f"Track: {track_link}\n"
        f"Support: {SUPPORT_EMAIL}\n"
        + _text_footer()
    )
    return {
        "subject": f"Shipped — Order #{order['order_number']}",
        "html": _shell("Order shipped", body, preheader=f"Order #{order['order_number']} is on the way — {carrier} {tracking}"),
        "text": text,
        "tags": [{"name": "type", "value": "shipping_confirmation"}, {"name": "order", "value": order["order_number"]}],
    }


# --------------------------------------------------------------------------- #
# 6. Order status update (confirmed, processing, delivered, cancelled)
# --------------------------------------------------------------------------- #
_STATUS_COPY = {
    "processing": ("We’re preparing your order", "Your order is being packed for shipment. You’ll get a tracking email when it leaves our warehouse."),
    "delivered":  ("Your order was delivered", "According to our shipping carrier, your CreatorMic Pro order was delivered. If anything looks off, reply to this email within 30 days for a full refund or replacement."),
    "cancelled":  ("Your order was cancelled", "Your CreatorMic Pro order has been cancelled and any authorized charge will be released back to your payment method within 5–10 business days."),
}


def order_status_update(order: dict, new_status: str) -> dict:
    heading, message = _STATUS_COPY.get(new_status, ("Order update", f"Your order status is now: {new_status}."))
    body = f"""
      <span class="badge">{html.escape(new_status.title())}</span>
      <h1 style="margin-top:12px">{html.escape(heading)}</h1>
      <p>{html.escape(message)}</p>
      <hr class="divider"/>
      <table class="tbl">
        <tr><td class="muted">Order</td><td><strong>#{html.escape(order['order_number'])}</strong></td></tr>
        <tr><td class="muted">Status</td><td>{html.escape(new_status.title())}</td></tr>
        <tr><td class="muted">Total</td><td>${float(order['total']):.2f}</td></tr>
      </table>
      <p style="margin-top:20px"><a href="{site_url('/track')}" class="btn">View my order</a></p>
    """
    text = (
        f"{heading}\n\n{message}\n\n"
        f"Order: #{order['order_number']}\n"
        f"Status: {new_status.title()}\n"
        f"Total: ${float(order['total']):.2f}\n\n"
        f"View: {site_url('/track')}\n"
        + _text_footer()
    )
    return {
        "subject": f"{heading} — #{order['order_number']}",
        "html": _shell(heading, body),
        "text": text,
        "tags": [{"name": "type", "value": f"status_{new_status}"}, {"name": "order", "value": order["order_number"]}],
    }


# --------------------------------------------------------------------------- #
# 7. Refund confirmation
# --------------------------------------------------------------------------- #
def refund_confirmation(order: dict, refund_amount: float, reason: str | None = None) -> dict:
    body = f"""
      <span class="badge">Refunded</span>
      <h1 style="margin-top:12px">Your refund is on the way.</h1>
      <p>We processed a refund of <strong>${refund_amount:.2f}</strong> for your order. Depending on your bank, funds typically appear on your statement within 5–10 business days.</p>
      <hr class="divider"/>
      <table class="tbl">
        <tr><td class="muted">Order</td><td><strong>#{html.escape(order['order_number'])}</strong></td></tr>
        <tr><td class="muted">Refund amount</td><td>${refund_amount:.2f}</td></tr>
        {f'<tr><td class="muted">Reason</td><td>{html.escape(reason)}</td></tr>' if reason else ''}
      </table>
      <p class="muted" style="margin-top:16px">If anything still needs sorting out, reply to this email and we’ll help.</p>
    """
    text = (
        f"Refund processed — ${refund_amount:.2f}\n\n"
        f"Order: #{order['order_number']}\n"
        f"Amount: ${refund_amount:.2f}\n"
        + (f"Reason: {reason}\n" if reason else "")
        + "\nFunds typically appear on your statement within 5–10 business days.\n"
        + _text_footer()
    )
    return {
        "subject": f"Refund processed — #{order['order_number']}",
        "html": _shell("Refund processed", body),
        "text": text,
        "tags": [{"name": "type", "value": "refund"}, {"name": "order", "value": order["order_number"]}],
    }


# --------------------------------------------------------------------------- #
# 8. Admin password reset
# --------------------------------------------------------------------------- #
def admin_password_reset(reset_url: str, expires_minutes: int) -> dict:
    body = f"""
      <span class="badge">Security</span>
      <h1 style="margin-top:12px">Reset your admin password</h1>
      <p>A password reset was requested for the CreatorMic Pro admin panel. If this was you, click the button below within the next <strong>{expires_minutes} minutes</strong>:</p>
      <p style="margin:20px 0"><a href="{html.escape(reset_url)}" class="btn">Reset my password</a></p>
      <p class="muted">Or paste this link into your browser:<br/><span style="word-break:break-all">{html.escape(reset_url)}</span></p>
      <hr class="divider"/>
      <p class="muted">If you didn’t request this, ignore this email — your password will remain unchanged. This link is single-use and expires in {expires_minutes} minutes.</p>
      <p class="muted">For your security, we will never ask you to reply to this email with your password.</p>
    """
    text = (
        "Reset your CreatorMic Pro admin password\n\n"
        f"A reset was requested. Open this link within {expires_minutes} minutes:\n"
        f"{reset_url}\n\n"
        "If you didn't request this, ignore this email.\n"
        + _text_footer()
    )
    return {
        "subject": "Reset your CreatorMic Pro admin password",
        "html": _shell("Reset password", body),
        "text": text,
        "tags": [{"name": "type", "value": "admin_password_reset"}],
    }
