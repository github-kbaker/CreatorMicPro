# CreatorMic Pro — PRD

## Original problem statement
Build a modern, mobile-first e-commerce website for CreatorMic Pro (creatormicpro.com) that replaces the existing Shopify storefront. The site sells wireless microphones, USB-C mics, Lightning mics, mic adapters, mobile audio accessories, and creator bundles.

## User choices (from `ask_human`)
- Payments: Stripe + PayPal
- Emails: Resend
- Product catalog: Seed with placeholder products
- Admin: Full admin panel with login
- Design: Modern tech/gadget "Apple-meets-DJI" aesthetic — white + charcoal + electric blue (#0066FF) accents; Cabinet Grotesk headings; glassmorphism.

## Architecture
- **Frontend**: React 19 + React Router 7 + Tailwind + Shadcn UI + Framer Motion. Sonner toasts. Client-side cart via `CartContext` + `localStorage`.
- **Backend**: FastAPI + Motor (async MongoDB). JWT admin auth (bcrypt). Stripe (claimable sandbox), PayPal REST v2 (sandbox), Resend transactional emails.
- **DB**: MongoDB (`test_database` in preview) — collections: `products`, `categories`, `orders`, `payment_transactions`, `contacts`, `subscribers`, `admins`, `blog_posts`, `coupons`.

## Implemented (2026-02)
- 6 categories + 9 seeded products across all categories (badges: Best Seller, New, Save $50, Save $70)
- 3 seeded blog posts
- Pages: Home, Shop, Product detail, Checkout, Payment success/cancel, About, Contact, FAQ, Shipping Policy, Refund Policy, Privacy Policy, Terms, Order Tracking, Blog, Blog Post, Support, Admin login, Admin dashboard, 404
- Shopping cart drawer (Sheet) with add/remove/quantity, subtotal, free shipping threshold ($50)
- Checkout with Stripe (production sandbox provisioned) + PayPal placeholder (returns 503 until PAYPAL_CLIENT_ID + PAYPAL_CLIENT_SECRET are provided)
- Coupon validation endpoint
- Order tracking (order_number + email lookup)
- Contact form + newsletter subscribe
- Admin JWT login, stats dashboard, orders management with tracking updates
- Legacy Shopify URL redirect map (`/collections/*`, `/policies/*`, `/pages/*`)
- SEO: per-page titles/meta/canonical/OG/Twitter cards, JSON-LD (Organization, Product, FAQPage), sitemap.xml, robots.txt
- Sticky mobile add-to-cart on product detail
- 22/22 backend tests passing

## Env vars (see `/app/backend/.env`)
- MONGO_URL, DB_NAME
- STRIPE_SECRET_KEY, STRIPE_PUBLISHABLE_KEY, STRIPE_ACCOUNT_ID, STRIPE_WEBHOOK_SECRET, STRIPE_ONBOARDING_URL
- PAYPAL_CLIENT_ID, PAYPAL_CLIENT_SECRET, PAYPAL_MODE
- RESEND_API_KEY, BUSINESS_SUPPORT_EMAIL, ORDER_NOTIFICATION_EMAIL
- JWT_SECRET, ADMIN_EMAIL, ADMIN_PASSWORD
- SHIPPING_ORIGIN, TAX_REGION, FRONTEND_URL

## Admin
- URL: `/admin/login`
- Email: admin@creatormicpro.com
- Password: CreatorMic2026!

## Backlog (P1)
- Real product photography (currently Unsplash placeholders)
- Wire real PayPal sandbox credentials
- Wire Resend API key + verified domain for emails
- CJ Dropshipping integration (schema fields already present on OrderLine)
- Product reviews UI
- Wishlist / accounts for buyers
- Server-side Stripe Tax (calc_only) once claimable sandbox is claimed

## Changelog

### 2026-02-02 — Iteration 8 (Inventory + Idempotency)
- Added stock guard in `_build_lines` (routes_checkout.py) — checkout rejects with HTTP 409 and a clear message when requested qty > available stock. No Stripe/PayPal session or pending order is created on stock-out.
- Added atomic `_decrement_stock(order_lines)` helper using `{sku, stock: {$gte: qty}}` positional filter so inventory can never go negative under a race.
- Wired decrement into both the Stripe paid transition (`_mark_paid_by_session`) and the PayPal capture path — both guarded by `payment_status != paid`, so duplicate Stripe webhooks or repeated `/paypal/capture` redirects decrement stock exactly once and send confirmation emails exactly once.
- PayPal capture now returns the existing `order_number` on repeated redirects so the confirmation page keeps working.
- Testing: 56/56 pytest (51 regression + 5 new — stock-out 409, sold-out copy, unknown-session 404, pending doesn't fabricate paid, double-invocation single-decrement invariant). Frontend smoke: category → shop → product → add-to-cart → drawer → payment/success server-verify all pass.

### 2026-02-02 — Iteration 7 (Code Quality P0 cleanup)
- Removed stale `/* eslint-disable no-console */` wrappers in `frontend/src/lib/logger.js` (dead directive — logger only calls `console.*` inside a helper, ESLint doesn't flag it in that scope).
- Re-audited hook dependencies in `CartContext.jsx`, `Shop.jsx`, `ProductDetail.jsx`, `Home.jsx`, `PaymentSuccess.jsx`, `AdminDashboard.jsx` — all dep arrays already correct; no changes required.
- Backend lint: clean (0 issues). Frontend lint: only 3 remaining warnings in third-party Shadcn `components/ui/*` (untouchable).
- Regression: `testing_agent` iteration_7 → 51/51 backend pytest pass + full frontend smoke pass.
- Known false positives explicitly not "fixed": Python `is None` (correct PEP 8), cart data in `localStorage` (no PII/secrets).
