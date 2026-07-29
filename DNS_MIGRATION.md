# DNS Migration Plan for creatormicpro.com

**Status**: The new CreatorMic Pro website is built and running at the preview URL. To point creatormicpro.com to the new site, you must first click **Deploy** in the Emergent UI. Deployment gives you the exact production hostname (usually `<app>.emergent.host` or a fixed IPv4). This document lists the DNS records you will need to change once you have that value.

Placeholders below marked `[NEW_...]` are filled in after deploy.

---

## 1. Pre-cutover checklist (do this first)

1. Reduce TTL on your current Shopify A record (`23.227.38.72`) and www CNAME to **300 seconds** at least 24 hours before cutover.
2. Export a full backup of your current DNS zone from Google Domains / your DNS provider.
3. Confirm the new preview site works end-to-end (all pages load, checkout test-mode passes).
4. Click **Deploy** in Emergent. Note the deployment hostname + IPv4 address(es) it gives you.
5. Add any domain verification TXT records the Emergent deploy flow asks for (usually `_emergent-verify.creatormicpro.com`).

---

## 2. Exact DNS record table

| Record | Host | Current value | New value | TTL | Action | Purpose |
|--------|------|---------------|-----------|-----|--------|---------|
| A | `@` | `23.227.38.72` (Shopify) | `[NEW_PRODUCTION_IPV4]` — provided after `Deploy` | 300 | **Replace** | Point root `creatormicpro.com` to the new website |
| AAAA | `@` | *(usually none for Shopify)* | `[NEW_PRODUCTION_IPV6]` if provided | 300 | Add if provided | IPv6 support (optional) |
| CNAME | `www` | `shops.myshopify.com` (or similar) | `[NEW_PRODUCTION_HOSTNAME]` — e.g. `creatormicpro.emergent.host` | 300 | **Replace** | Point `www.creatormicpro.com` to the new website |
| TXT | `@` | Shopify verification e.g. `shopify-verification-code=...` | *(delete after cutover)* | 300 | **Delete after cutover confirmed** | Removes obsolete Shopify domain-ownership verification |
| TXT | `_emergent-verify` | *(none)* | `[VALUE_FROM_EMERGENT_DEPLOY_FLOW]` | 300 | **Add** | Verifies domain ownership with the new host |

If Emergent's deploy platform gives you a hostname instead of a fixed IPv4 (this is common with edge-hosted platforms), replace the root A record with a **CNAME flattening** / **ALIAS** / **ANAME** record instead:

| Record | Host | New value | TTL | Action | Purpose |
|--------|------|-----------|-----|--------|---------|
| ALIAS / ANAME (or CNAME-flat) | `@` | `[NEW_PRODUCTION_HOSTNAME]` | 300 | **Replace A record with ALIAS** | Some providers (Google Domains) don't support ALIAS — use a CNAME on the root only if your DNS provider allows "CNAME flattening"; otherwise use a **fixed IPv4** provided by Emergent Deploy. |

---

## 3. EMAIL DNS RECORDS — DO NOT TOUCH

Before making any changes, **inspect and preserve** every one of these records. If you delete an SPF/DKIM/DMARC record you will break existing email deliverability.

| Record | Host | Purpose | Action |
|--------|------|---------|--------|
| MX | `@` | Delivers incoming email | **KEEP AS-IS** |
| TXT (SPF) | `@` | `v=spf1 include:...` | **KEEP AS-IS** |
| TXT (DKIM) | `<selector>._domainkey` | Email signing | **KEEP AS-IS** |
| TXT (DMARC) | `_dmarc` | Anti-spoofing policy | **KEEP AS-IS** |
| CNAME | `mail` / `email` / `smtp` (if any) | Email hosting | **KEEP AS-IS** |

If you plan to send transactional emails from the new site with Resend, you'll add **new** DKIM records for Resend later — those are additive and won't disturb your existing MX / SPF / DKIM.

---

## 4. Shopify-specific cleanup

The following records should be **identified** now, but **only removed after the new site is fully verified in production**:

| Record | Value hint | Notes |
|--------|-----------|-------|
| A `@` | `23.227.38.72` | Shopify root A — REPLACE with new IPv4 (step 2) |
| CNAME `www` | `shops.myshopify.com` | REPLACE with new host (step 2) |
| TXT `@` | `shopify-verification-code=...` | Remove after cutover confirmed |
| TXT `_shopify-*` (if any) | domain verification / delegation | Remove after cutover confirmed |

---

## 5. Cutover procedure (step-by-step)

1. Reduce all TTLs to 300 (24 hours before)
2. Wait for previous TTL to expire
3. Back up current DNS zone (export)
4. Confirm preview URL works: `https://<emergent-preview>.preview.emergentagent.com`
5. Click **Deploy** in Emergent UI → note the new IPv4 / hostname
6. Add `_emergent-verify` TXT record
7. Replace the Shopify **A record** (`23.227.38.72` → `[NEW_IPV4]`)
8. Replace the Shopify **www CNAME** (`shops.myshopify.com` → `[NEW_HOSTNAME]`)
9. Preserve **MX, SPF, DKIM, DMARC** as-is
10. Wait for propagation (5–30 min after TTL expiry)
11. Enable the production SSL certificate (Emergent will provision Let's Encrypt automatically once DNS resolves)
12. Test `https://creatormicpro.com` — should load new site
13. Test `https://www.creatormicpro.com` — should load new site (or redirect to root, depending on your canonical choice)
14. Test HTTP → HTTPS redirection
15. Test www ↔ root redirection
16. Place a $1 test order via Stripe test card (`4242 4242 4242 4242`)
17. Send a test message through `/contact`
18. Monitor DNS propagation with https://dnschecker.org
19. Delete the Shopify verification TXT after 48 hours of successful operation
20. **Keep the DNS backup for at least 7 days** in case rollback is needed

---

## 6. Rollback plan

If anything critical fails within the first 7 days, restore these records from your DNS backup:
- A `@` → `23.227.38.72`
- CNAME `www` → `shops.myshopify.com`
- Delete `_emergent-verify` TXT

DNS propagation on rollback takes 5–30 min at TTL=300.

---

## 7. Shopify → new site 301 redirect map

Implemented client-side in the app (`/app/frontend/src/components/ShopifyRedirects.jsx`). For SEO-critical 301s, add these to `/app/frontend/public/_redirects` (Netlify/Cloudflare Pages format) or as server rewrites on your host:

```
/collections/all                    /shop                         301
/collections/*                      /shop?category=:splat         301
/products/:handle                   /products/:handle             301
/pages/contact                      /contact                      301
/pages/about                        /about                        301
/pages/faq                          /faq                          301
/pages/blog                         /blog                         301
/pages/support                      /support                      301
/policies/refund-policy             /refund-policy                301
/policies/privacy-policy            /privacy-policy               301
/policies/terms-of-service          /terms-of-service             301
/policies/shipping-policy           /shipping-policy              301
/apps/orders                        /track                        301
```

---

## 8. What you still owe to complete migration

1. **Click Deploy** in Emergent → gives you `[NEW_IPV4]` / `[NEW_HOSTNAME]`
2. Get **PayPal Live** (or Sandbox) client_id + secret from https://developer.paypal.com
3. Get **Resend** API key + verify sending domain at https://resend.com
4. Confirm the exact **DNS host provider** so we know whether ALIAS / CNAME flattening is supported for the root
