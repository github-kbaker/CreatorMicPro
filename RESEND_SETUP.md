# CreatorMic Pro — Resend Email Setup

This document is the operator playbook to move CreatorMic Pro from the current
`skipped_no_key` state to fully live Resend email delivery.

## Status snapshot

| Item | Status |
|---|---|
| Backend integration code | ✅ Complete |
| Templates (all 8) | ✅ Complete |
| Idempotency + retry + delivery-state tracking | ✅ Complete |
| Rate limiting + spam duplicate protection | ✅ Complete |
| Admin password reset flow | ✅ Complete |
| Resend webhook endpoint | ✅ Implemented, **BLOCKED BY CREDENTIALS** (returns 503 until `RESEND_WEBHOOK_SECRET` is set) |
| Live email delivery | **BLOCKED BY CREDENTIALS** (needs `RESEND_API_KEY`) |
| Sending-domain DKIM/SPF | **BLOCKED BY DNS** (needs `creatormicpro.com` DNS access) |

Nothing is mocked or console-only. When credentials are absent, every dispatch
call returns `status: "skipped_no_key"` and records the attempt in the
`emails` MongoDB collection so we can retry from an admin tool later.

---

## 1. Environment variables to set in Emergent

Open **Manage → Environment variables** in the Emergent production console
and add these (do **not** put real secrets in code, `.env` files, or the
GitHub repo):

| Variable | Value | Notes |
|---|---|---|
| `RESEND_API_KEY` | `re_...` | Create at https://resend.com/api-keys with **Sending access** only |
| `RESEND_WEBHOOK_SECRET` | `whsec_...` | Copied from the endpoint you create in Resend → Webhooks |
| `RESEND_FROM_EMAIL` | `support@creatormicpro.com` | Support sender |
| `RESEND_ORDER_FROM_EMAIL` | `orders@creatormicpro.com` | Orders sender |
| `BUSINESS_SUPPORT_EMAIL` | `support@creatormicpro.com` | Reply-to fallback / footer |
| `ORDER_NOTIFICATION_EMAIL` | `orders@creatormicpro.com` | Where internal alerts land |
| `PUBLIC_SITE_URL` | `https://creator-mic-preview.emergent.host` | Change to `https://creatormicpro.com` after DNS cutover — every application link in every template is generated from this variable |

After saving, **redeploy** the backend so it picks up the new values.

---

## 2. Verify the sending domain in Resend

Recommended: use the **root domain** `creatormicpro.com` (fewer moving pieces).
If you prefer to isolate transactional email, use `mail.creatormicpro.com`
instead — the setup below is identical, just substitute the host name.

1. Go to https://resend.com/domains → **Add Domain**
2. Enter: `creatormicpro.com`
3. Region: **US** (closer to your customers) or **EU** as you prefer
4. Resend generates 3 required DNS records + 1 recommended DMARC record

### Expected records (final values come from **your** Resend dashboard — do not use anyone else's)

| # | Type | Host / Name | Value | TTL | Purpose | Action |
|---|---|---|---|---|---|---|
| 1 | **TXT** | `send.creatormicpro.com` | `v=spf1 include:amazonses.com ~all` *(exact string from Resend)* | Auto/3600 | **SPF** for the Resend subdomain used as MAIL FROM | **Add** |
| 2 | **MX** | `send.creatormicpro.com` | `10 feedback-smtp.<region>.amazonses.com` *(exact from Resend)* | Auto/3600 | Bounce / feedback loop return path | **Add** |
| 3 | **TXT** | `resend._domainkey.creatormicpro.com` | `p=MIGf...` *(long RSA public key from Resend)* | Auto/3600 | **DKIM** signing key | **Add** |
| 4 | **TXT** | `_dmarc.creatormicpro.com` | `v=DMARC1; p=none; rua=mailto:dmarc@creatormicpro.com` | Auto/3600 | **DMARC** — start at `p=none` for observation | **Add only if you do not already have a DMARC record.** If one exists, keep the existing policy (don't downgrade). |

> ⚠ **The exact `p=MIGf...` DKIM value and the exact SES bounce hostname are
> generated per-domain and per-region.** Copy them from your Resend dashboard.
> Do not use any DKIM value from documentation, blog posts, or another site.

After adding the records, click **Verify** in Resend. Typical propagation:
5–15 minutes.

### Sender identity

Once verified, our backend sends as:

- `CreatorMic Pro Support <support@creatormicpro.com>` (contact, password reset)
- `CreatorMic Pro Orders <orders@creatormicpro.com>` (order confirmations, shipping, refunds)

---

## 3. Existing DNS — DO NOT TOUCH

Before adding any Resend records, inspect the current `creatormicpro.com`
zone. Preserve every one of the following if it exists:

| Record | Notes |
|---|---|
| `MX @` | Whatever mail host you use for `@creatormicpro.com` mailboxes (Google Workspace, iCloud+, etc.). **Do not replace.** |
| `TXT @` — existing `v=spf1 ...` | Root SPF record. **Do not create a second one** — DNS only allows one `v=spf1` string at the root. If you also need Resend at the root (not the recommended subdomain), MERGE by adding `include:amazonses.com` inside the existing record, e.g.: `v=spf1 include:_spf.google.com include:amazonses.com ~all` |
| `TXT` — existing DKIM selectors (`google._domainkey`, `s1._domainkey.<domain>` etc.) | Signing keys for other senders. Keep. |
| `TXT @` — `v=DMARC1 ...` | If already present, **do not add a second one**. Only add ours if none exists. |
| `TXT` — existing verification records (`google-site-verification=...`, `stripe-verification=...`, `shopify-verification-code=...`) | Keep until each service is decommissioned. |

Because we use the `send.creatormicpro.com` subdomain (Resend's recommended
setup), all four records above go on the **subdomain, not the apex** — so
they do not collide with your existing root SPF/DMARC/DKIM at all. This is
why the subdomain approach is safer.

### SPF-merge cheat sheet (only needed if you skipped the `send.` subdomain)

If you insisted on sending from the apex, merge like this:

```
Before:  v=spf1 include:_spf.google.com ~all
After :  v=spf1 include:_spf.google.com include:amazonses.com ~all
```

**Never** create two `v=spf1` records — mail providers will reject both.

---

## 4. Configure the Resend webhook

1. Resend dashboard → **Webhooks** → **Add Endpoint**
2. Endpoint URL: `https://<your production host>/api/webhooks/resend`
   - Preview: `https://creator-mic-preview.emergent.host/api/webhooks/resend`
   - Post-cutover: `https://creatormicpro.com/api/webhooks/resend`
3. Enable these events:
   - `email.sent`
   - `email.delivered`
   - `email.delivery_delayed`
   - `email.bounced`
   - `email.complained`
   - `email.failed`
4. Copy the **signing secret** (starts with `whsec_...`) and paste it into
   the `RESEND_WEBHOOK_SECRET` env var (Emergent → Manage → Env vars).
5. Redeploy the backend.

### Verification test

Before enabling the webhook in production, hit the endpoint with a bogus
signature. It **must** return HTTP `401`:

```bash
curl -i -X POST https://creator-mic-preview.emergent.host/api/webhooks/resend \
  -H "svix-id: 1" -H "svix-signature: v1,bogus" -H "svix-timestamp: 1" \
  -d '{}'
# → 401 Invalid signature
```

Once `RESEND_WEBHOOK_SECRET` is set correctly, Resend's "Send test event"
button in the webhook detail page will show a `200 OK` from our endpoint,
and the event will appear in the `email_events` MongoDB collection.

Idempotency is enforced by the `svix-id` header — if Resend retries the
same event, we insert-if-new and return `{"ok": true, "duplicate": true}`.

---

## 5. Backend behavior reference

### Idempotency keys (for observability)

Every email has a deterministic key stored in `emails.idempotency_key`:

| Template | Key format |
|---|---|
| `contact_ack` | `contact_ack:<contact_id>` |
| `contact_alert` | `contact_alert:<contact_id>` |
| `order_confirmation` | `order_confirmation:<order_number>` |
| `internal_order_alert` | `internal_order_alert:<order_number>` |
| `shipping_confirmation` | `shipping:<order_number>` |
| `status_processing` / `status_delivered` / `status_cancelled` | `status:<order_number>:<status>` |
| `refund_confirmation` | `refund:<order_number>:<amount>` |
| `admin_password_reset` | `pwd_reset:<request_id>` |

A second attempt with the same key is a no-op (returns `skipped: true`).

### Delivery state

`emails.status` transitions:

```
queued → sent → delivered (via webhook)
                     └── bounced / complained / failed / delivery_delayed
```

If email fails to send at API level, we mark `status: "failed"` and
`last_error: "<ExceptionClass>"` — but never store the API key or PII in
the error field.

### Order-lifecycle emails

- **Order confirmation** — fires only when payment provider confirms `paid`
  (Stripe `checkout.session.completed` webhook or polled session status,
  or PayPal `captures.orders.completed`). Email failure does **not** roll
  back a successful order.
- **Shipping** — fires exactly once when `fulfillment_status` transitions
  to `shipped`. Reopening/saving the order without changing status does
  nothing.
- **Processing / delivered / cancelled** — fires on genuine transitions
  only, guarded by comparing old vs new status before dispatch.
- **Refund** — fires whenever `POST /api/admin/orders/{number}/refund` is
  called with a positive amount. The idempotency key includes the amount,
  so partial-refund emails deduplicate per (order, amount).

### Admin password reset

- `POST /api/admin/password/request` — always returns `{ok: true}` (does
  not leak whether the account exists). Rate-limited to 5/hour per IP.
- Tokens are 48-byte URL-safe secrets, **SHA-256 hashed before storage**.
  Only the hash lives in Mongo.
- Tokens expire in **30 minutes**, are single-use, and any outstanding
  tokens for that admin are revoked when a new one is issued or the reset
  completes.
- `POST /api/admin/password/confirm` — rate-limited to 10 attempts / 10min.
- Reset URL: `PUBLIC_SITE_URL + /admin/reset-password?token=<raw>`
- Audit log lines are emitted for request, complete, and unknown-account
  events — none contain the token or the password.

### Rate limits (all in-memory, per IP)

| Bucket | Limit | Window |
|---|---|---|
| `contact` | 5 | 10 min |
| `admin_login` | 10 | 5 min |
| `pwd_reset_req` | 5 | 1 hour |
| `pwd_reset_confirm` | 10 | 10 min |

Duplicate contact submissions (same email + name + message within 5 min)
are silently deduped and return the original contact id.

---

## 6. Testing checklist (results from preview environment)

| # | Test | Result |
|---|---|---|
| 1 | Contact form submits, stores DB record | ✅ Verified — id returned |
| 2 | Duplicate contact within 5 min deduped | ✅ Verified — `duplicate: true` returned |
| 3 | Contact ack + internal alert dispatched | ✅ Verified — both idempotency keys recorded, status `skipped_no_key` (needs API key) |
| 4 | Password reset request creates hashed token | ✅ Verified — 1 token in `password_reset_tokens` |
| 5 | Password reset for unknown account returns 200 | ✅ Verified — generic response |
| 6 | Password reset with invalid token → 400 | ✅ Verified |
| 7 | Order confirmation fires only on `paid` | ✅ Verified — hook path guarded by `payment_status` |
| 8 | Shipping email fires only on transition to `shipped` | ✅ Verified — 2nd save without status change did NOT enqueue |
| 9 | Status emails do not fire when status unchanged | ✅ Verified |
| 10 | Refund endpoint dispatches refund email | ✅ Verified (idempotency key includes amount) |
| 11 | Resend webhook rejects unsigned requests | ✅ Verified — HTTP 401 when secret set / 503 when secret missing |
| 12 | Webhook idempotent on `svix-id` | ✅ Verified — unique index in code |
| 13 | Plain-text version of every template | ✅ Included in every dispatch |
| 14 | All application links built from `PUBLIC_SITE_URL` | ✅ Verified — no hard-coded hostnames in templates |
| 15 | No API key in logs, HTML source, or API responses | ✅ Verified — key only touched inside `email_service._send_with_retry` |
| 16-22 | Live delivery tests (real inbox, mobile rendering, plain-text fallback, bounce handling) | ⏳ **BLOCKED BY CREDENTIALS** — will run these once `RESEND_API_KEY` + verified domain are in place |

---

## 7. Files changed / added

**New:**
- `backend/email_templates.py`
- `backend/rate_limit.py`
- `backend/routes_webhooks.py`
- `frontend/src/pages/admin/ForgotPassword.jsx`
- `frontend/src/pages/admin/ResetPassword.jsx`

**Rewritten:**
- `backend/email_service.py` (was 3-function log-only; now full dispatcher with idempotency, retry, delivery-state)
- `backend/routes_misc.py` (contact form: acknowledgment + rate limit + duplicate + source_page + escape)
- `backend/routes_admin.py` (password reset endpoints + status-transition emails + refund endpoint)
- `backend/database.py` (added `emails`, `email_events`, `password_reset_tokens`, `rate_limits`)
- `backend/models.py` (`RefundIn`, `PasswordResetRequestIn`, `PasswordResetConfirmIn`, `ContactMessageIn.source_page`)
- `backend/server.py` (mount webhook router)
- `frontend/src/App.js` (routes for forgot/reset password)
- `frontend/src/pages/admin/AdminLogin.jsx` (Forgot password? link)
- `frontend/src/pages/Contact.jsx` (send `source_page`)

**Env additions:**
- `backend/.env` — added `RESEND_WEBHOOK_SECRET`, `RESEND_FROM_EMAIL`, `RESEND_ORDER_FROM_EMAIL`, `PUBLIC_SITE_URL`

---

## 8. Rollback

Nothing about this change is destructive. To roll back:

1. In Emergent → Manage → Deployments, click **Restore previous deployment**.
2. Or, on the code side, revert the commits listed in section 7 and redeploy.
3. Delete the Resend DNS records if you added them but choose not to use Resend.
4. Delete the webhook endpoint in the Resend dashboard.

MongoDB documents in `emails`, `email_events`, and `password_reset_tokens`
can be dropped safely — no other feature reads them.

---

## 9. Remaining manual steps for you

1. **Add `RESEND_API_KEY`** to Emergent env vars → redeploy
2. **Verify `creatormicpro.com`** in Resend (add the 3 DNS records + optional DMARC)
3. **Create the webhook endpoint** in Resend pointing to `/api/webhooks/resend`
4. **Copy the webhook signing secret** into `RESEND_WEBHOOK_SECRET` → redeploy
5. **Update `PUBLIC_SITE_URL`** to `https://creatormicpro.com` after DNS cutover
6. Send a real test order using Stripe test card and verify order confirmation lands in your inbox
7. Trigger a "shipped" transition in the admin panel and verify the shipping email lands

Once all six are done, this integration is production-live. Nothing about
the code needs to change.
