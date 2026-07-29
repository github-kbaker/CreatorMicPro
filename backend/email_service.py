"""Resend transactional email helper.

If RESEND_API_KEY is not configured the send is skipped (logged only)."""
import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)

_RESEND_KEY = os.environ.get("RESEND_API_KEY", "").strip()
SUPPORT_EMAIL = os.environ.get("BUSINESS_SUPPORT_EMAIL", "support@creatormicpro.com")
ORDER_EMAIL = os.environ.get("ORDER_NOTIFICATION_EMAIL", "orders@creatormicpro.com")
FROM_ADDRESS = f"CreatorMic Pro <{SUPPORT_EMAIL}>"


def _send(to: str, subject: str, html: str, from_addr: Optional[str] = None) -> bool:
    if not _RESEND_KEY:
        logger.info("[email skipped - no RESEND_API_KEY] to=%s subject=%s", to, subject)
        return False
    try:
        import resend

        resend.api_key = _RESEND_KEY
        resend.Emails.send(
            {
                "from": from_addr or FROM_ADDRESS,
                "to": [to],
                "subject": subject,
                "html": html,
            }
        )
        return True
    except Exception as e:  # noqa: BLE001
        logger.exception("Resend send failed: %s", e)
        return False


def send_order_confirmation(order: dict) -> bool:
    lines_html = "".join(
        f"<tr><td style='padding:8px 0'>{l['product_name']} — {l['variant_name']} × {l['quantity']}</td>"
        f"<td style='padding:8px 0;text-align:right'>${l['line_total']:.2f}</td></tr>"
        for l in order["lines"]
    )
    html = f"""
    <div style="font-family:Manrope,Arial,sans-serif;max-width:560px;margin:0 auto;color:#1D1D1F">
      <h2 style="letter-spacing:-0.02em">Order Confirmed — #{order['order_number']}</h2>
      <p>Thanks for shopping with CreatorMic Pro. We received your order and will notify you when it ships.</p>
      <table style="width:100%;border-top:1px solid #E5E5EA;border-bottom:1px solid #E5E5EA;margin:16px 0">
        {lines_html}
      </table>
      <p><strong>Total: ${order['total']:.2f}</strong></p>
      <p style="color:#86868B;font-size:12px">Need help? Reply to this email or write us at {SUPPORT_EMAIL}.</p>
    </div>
    """
    return _send(order["email"], f"Your CreatorMic Pro order #{order['order_number']}", html)


def send_admin_order_notification(order: dict) -> bool:
    html = f"""
    <p>New paid order <strong>#{order['order_number']}</strong> — ${order['total']:.2f}</p>
    <p>Buyer: {order['email']}</p>
    """
    return _send(ORDER_EMAIL, f"New order #{order['order_number']}", html)


def send_contact_notification(msg: dict) -> bool:
    html = f"""
    <h3>New contact message</h3>
    <p><strong>From:</strong> {msg['name']} &lt;{msg['email']}&gt;</p>
    <p><strong>Subject:</strong> {msg.get('subject') or '(none)'}</p>
    <p>{msg['message']}</p>
    """
    return _send(ORDER_EMAIL, f"Contact form: {msg.get('subject') or msg['name']}", html)
