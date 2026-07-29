# CreatorMic Pro

Modern, mobile-first e-commerce site for **CreatorMic Pro** — wireless microphones and mobile audio accessories for TikTok creators, YouTubers, podcasters, and mobile journalists. Independent of Shopify.

**Live**: [creator-mic-preview.emergent.host](https://creator-mic-preview.emergent.host)
**Domain (target)**: [creatormicpro.com](https://creatormicpro.com)

---

## Table of contents

- [Tech stack](#tech-stack)
- [Features](#features)
- [Project structure](#project-structure)
- [Local development](#local-development)
- [Environment variables](#environment-variables)
- [Seeded data](#seeded-data)
- [API reference](#api-reference)
- [Admin panel](#admin-panel)
- [Payments (Stripe + PayPal)](#payments-stripe--paypal)
- [Transactional email (Resend)](#transactional-email-resend)
- [SEO](#seo)
- [Deployment](#deployment)
- [DNS migration from Shopify](#dns-migration-from-shopify)
- [Testing](#testing)
- [Roadmap](#roadmap)

---

## Tech stack

| Layer          | Technology                                                 |
|----------------|------------------------------------------------------------|
| Frontend       | React 19, React Router 7, Tailwind CSS, shadcn/ui, Sonner  |
| Backend        | FastAPI (Python 3.11+), Motor (async MongoDB), PyJWT       |
| Database       | MongoDB                                                    |
| Payments       | Stripe Checkout Sessions, PayPal REST v2                   |
| Emails         | Resend                                                     |
| Auth           | JWT (bcrypt-hashed admin credentials)                      |
| Hosting        | Emergent (preview + production)                            |
| Fonts          | Cabinet Grotesk (headings) + Manrope (body)                |

---

## Features

- **Storefront**: Home, Shop with category & search filters, Product detail with image gallery + variants + tabs, cart drawer, checkout, payment success/cancel, order tracking
- **Content**: About, Contact form, FAQ (with schema), Shipping / Refund / Privacy / Terms policy pages, Blog with individual post pages, Support hub
- **Commerce**: Product catalog with variants, coupons, free-shipping threshold, tax & shipping placeholders, order-number + email tracking lookup
- **Admin panel** at `/admin`: revenue stats, order fulfillment updates + tracking numbers, contact inbox, subscriber list
- **SEO**: Per-page `<title>`, meta description, canonical, Open Graph, Twitter Card, JSON-LD (`Organization`, `Product`, `FAQPage`), sitemap, robots.txt
- **Shopify migration**: 301-style client redirects for `/collections/*`, `/policies/*`, `/pages/*`, `/apps/orders`
- **Mobile-first**: Sticky purchase bar on product pages, responsive navigation, `prefers-reduced-motion` support
- **Accessibility**: Semantic HTML, focus rings, WCAG-AA contrast, `data-testid` on every interactive element

---

## Project structure

```
/app
├── backend/
│   ├── server.py                # FastAPI app entry (mounts routers, startup seed)
│   ├── auth.py                  # JWT + bcrypt helpers, require_admin dependency
│   ├── database.py              # Motor client + collection handles
│   ├── models.py                # Pydantic models (Product, Order, etc.)
│   ├── email_service.py         # Resend helper (order/contact notifications)
│   ├── seed_data.py             # Idempotent seed for categories, products, blog, admin
│   ├── routes_catalog.py        # /api/products, /api/categories, /api/blog
│   ├── routes_checkout.py       # /api/checkout, Stripe + PayPal, webhooks, coupons
│   ├── routes_misc.py           # /api/contact, /api/subscribe, /api/orders/track
│   ├── routes_admin.py          # /api/admin/*
│   ├── requirements.txt
│   └── .env
├── frontend/
│   ├── public/
│   │   ├── index.html           # SEO meta + preconnects
│   │   ├── robots.txt
│   │   └── sitemap.xml
│   └── src/
│       ├── App.js               # Router + providers
│       ├── index.css            # Tailwind + design tokens + font imports
│       ├── lib/api.js           # axios client + money formatter
│       ├── context/CartContext.jsx
│       ├── components/          # Header, Footer, CartDrawer, ProductCard, SEO, ShopifyRedirects
│       └── pages/
│           ├── Home.jsx
│           ├── Shop.jsx
│           ├── ProductDetail.jsx
│           ├── Checkout.jsx
│           ├── PaymentSuccess.jsx / PaymentCancel.jsx
│           ├── About.jsx
│           ├── Contact.jsx
│           ├── FAQ.jsx
│           ├── PolicyPage.jsx + ShippingPolicy / RefundPolicy / PrivacyPolicy / Terms
│           ├── OrderTracking.jsx
│           ├── Blog.jsx + BlogPost.jsx
│           ├── Support.jsx
│           ├── admin/AdminLogin.jsx + AdminDashboard.jsx
│           └── NotFound.jsx
├── DNS_MIGRATION.md             # Full DNS cutover plan (Shopify → new site)
└── README.md                    # (this file)
```

---

## Local development

### Prerequisites

- Node.js 20+
- Yarn (do **not** use npm)
- Python 3.11+
- MongoDB running locally (or a connection string to an Atlas cluster)

### Backend

```bash
cd backend
pip install -r requirements.txt
# Configure backend/.env (see below)
uvicorn server:app --reload --port 8001
```

The API is served under `http://localhost:8001/api`.

### Frontend

```bash
cd frontend
yarn install
yarn start
```

Frontend runs on `http://localhost:3000` and proxies `/api` requests to `REACT_APP_BACKEND_URL`.

---

## Environment variables

### `backend/.env`

```env
# --- DB ---
MONGO_URL="mongodb://localhost:27017"
DB_NAME="creatormic_pro"

# --- CORS ---
CORS_ORIGINS="*"

# --- Stripe ---
STRIPE_SECRET_KEY=sk_test_...
STRIPE_PUBLISHABLE_KEY=pk_test_...
STRIPE_WEBHOOK_SECRET=whsec_...
STRIPE_MODE=test           # or "live"

# --- PayPal (leave blank to disable PayPal checkout) ---
PAYPAL_CLIENT_ID=
PAYPAL_CLIENT_SECRET=
PAYPAL_MODE=sandbox         # or "live"

# --- Resend (leave blank to log emails only) ---
RESEND_API_KEY=
BUSINESS_SUPPORT_EMAIL=support@creatormicpro.com
ORDER_NOTIFICATION_EMAIL=orders@creatormicpro.com

# --- Admin auth ---
JWT_SECRET=<generate a 64-char random string>
JWT_ALGORITHM=HS256
ADMIN_EMAIL=admin@creatormicpro.com
ADMIN_PASSWORD=<strong password>

# --- Misc ---
SHIPPING_ORIGIN="United States"
TAX_REGION="US"
FRONTEND_URL=https://creatormicpro.com
```

> The admin user is **idempotently seeded** on startup — if the record already exists, the `ADMIN_PASSWORD` value in `.env` is re-hashed and updated so `.env` is always the source of truth.

### `frontend/.env`

```env
REACT_APP_BACKEND_URL=http://localhost:8001
```

In production this becomes `https://creatormicpro.com` (or the emergent.host URL).

---

## Seeded data

On backend startup, `seed_data.py` idempotently seeds:

- **6 categories**: Wireless Lavalier, USB-C Mics, Lightning Mics, Adapters, Mobile Accessories, Creator Bundles
- **9 products** with variants, features, specs, and stock
- **3 blog posts**
- **1 admin user** (from `ADMIN_EMAIL` / `ADMIN_PASSWORD`)

Placeholder product photography comes from Unsplash. Replace with real photography before launch.

---

## API reference

All endpoints are prefixed with `/api`.

### Public

| Method | Path                                    | Description                                        |
|-------:|-----------------------------------------|----------------------------------------------------|
| GET    | `/health`                               | Liveness probe                                     |
| GET    | `/categories`                           | List categories                                    |
| GET    | `/products`                             | List products (query: `category`, `featured`, `q`) |
| GET    | `/products/{handle}`                    | Product detail                                     |
| GET    | `/blog`                                 | List blog posts                                    |
| GET    | `/blog/{slug}`                          | Blog post detail                                   |
| POST   | `/contact`                              | Submit contact form                                |
| POST   | `/subscribe`                            | Newsletter subscribe                               |
| POST   | `/checkout`                             | Create Stripe or PayPal checkout                   |
| GET    | `/payments/status/{session_id}`         | Check Stripe payment status                        |
| POST   | `/paypal/capture/{paypal_order_id}`     | Capture a PayPal order after buyer approval        |
| POST   | `/stripe/webhook`                       | Stripe webhook receiver                            |
| POST   | `/coupons/validate`                     | Validate a coupon code                             |
| GET    | `/orders/track?order_number=&email=`    | Public order tracking                              |

### Admin (Bearer JWT required)

| Method | Path                                    | Description                                        |
|-------:|-----------------------------------------|----------------------------------------------------|
| POST   | `/admin/login`                          | Exchange email + password for a JWT                |
| GET    | `/admin/me`                             | Current admin                                      |
| GET    | `/admin/stats`                          | Revenue + counts                                   |
| GET    | `/admin/orders`                         | List all orders                                    |
| PUT    | `/admin/orders/{order_number}`          | Update fulfillment status / tracking number        |
| GET    | `/admin/contacts`                       | List contact messages                              |
| GET    | `/admin/subscribers`                    | List newsletter subscribers                        |
| POST   | `/admin/products`                       | Create a product                                   |
| PUT    | `/admin/products/{handle}`              | Update a product                                   |
| DELETE | `/admin/products/{handle}`              | Delete a product                                   |
| POST   | `/admin/blog`                           | Create a blog post                                 |

Auth header format: `Authorization: Bearer <JWT>`

---

## Admin panel

Live at `/admin/login`. Uses JWT stored in `localStorage`.

Features:
- Revenue & order counts
- Order table with inline **fulfillment status** dropdown and **tracking number** field
- Contact message inbox
- Subscriber list

---

## Payments (Stripe + PayPal)

### Stripe (primary)

- Test card: `4242 4242 4242 4242`, any future expiry, any CVC
- Flow: frontend `POST /api/checkout` → backend creates `checkout.Session` → 302 to `session.url` → Stripe redirects to `/payment/success?session_id=...`
- Confirmation happens via **both** frontend polling (`GET /api/payments/status/:id`) and Stripe webhook (`POST /api/stripe/webhook`)

To go live:
1. Claim your Stripe sandbox in the Stripe dashboard
2. Switch to live secret keys in `backend/.env`
3. Set `STRIPE_MODE=live`
4. Register the webhook endpoint in Stripe → copy `whsec_...` into `STRIPE_WEBHOOK_SECRET`

### PayPal (secondary)

- Uses PayPal REST v2 via `httpx`
- Buyer is redirected to PayPal's approve URL, then returned to `/payment/success?paypal_order_id=...`
- Frontend calls `POST /api/paypal/capture/:id` to finalize

To enable:
1. Create an app at https://developer.paypal.com
2. Copy `client_id` + `client_secret` into `backend/.env`
3. Set `PAYPAL_MODE=sandbox` (or `live`)

Until credentials are set, the API returns **HTTP 503** for `provider=paypal` and the checkout page hides the option gracefully.

---

## Transactional email (Resend)

Emails sent:
- Order confirmation to buyer (on paid Stripe / PayPal order)
- New-order notification to `ORDER_NOTIFICATION_EMAIL`
- Contact form notification to `ORDER_NOTIFICATION_EMAIL`

To enable:
1. Create an account at https://resend.com
2. Verify your sending domain (`creatormicpro.com`) via the DNS records Resend provides
3. Add the API key to `RESEND_API_KEY` in `backend/.env`

Until the API key is set, all sends are **silently logged** — the app continues to work end-to-end.

---

## SEO

- Per-page titles, descriptions, canonicals via the `<SEO />` component (`frontend/src/components/SEO.jsx`)
- JSON-LD: `Organization` (home), `Product` (PDP), `FAQPage` (home + FAQ), `Article` (blog posts)
- `public/robots.txt` allows crawlers, disallows `/admin`, `/checkout`, `/payment`
- `public/sitemap.xml` lists all static routes
- Google Search Console verification placeholder and Google Analytics placeholder are in `public/index.html`

---

## Deployment

This project is deployed on [Emergent](https://emergent.sh).

1. **Preview** in the Emergent UI while iterating
2. Click **Publish** in the top toolbar (previously named "Deploy")
3. Configure production env vars in the **Manage** tab (do not rely on the dev `backend/.env`)
4. Link `creatormicpro.com` via **Manage → Link domain → Entri**, or set DNS manually per `DNS_MIGRATION.md`

Cost (as of 2026): **50 credits/month** per deployed app. Redeploys are free.

---

## DNS migration from Shopify

Full step-by-step plan lives in [`DNS_MIGRATION.md`](./DNS_MIGRATION.md). Highlights:

- **Preserve**: MX, SPF, DKIM, DMARC (email records)
- **Replace**: `A @ 23.227.38.72` → new host, `CNAME www shops.myshopify.com` → new host
- **Add**: `_emergent-verify` TXT (if required by Emergent)
- **Delete after cutover**: Shopify verification TXT records

Recommended: use **Entri** (built into the Emergent Manage tab) — it writes non-destructive DNS records for you and preserves email.

---

## Testing

Backend tests are pytest-based:

```bash
cd backend
pytest tests/ -v
```

Covers: health, catalog, admin auth, checkout, tracking, coupons, blog (**22/22 passing**).

Frontend can be smoke-tested by running the app and clicking through `/`, `/shop`, `/products/creatormic-pro-wireless-duo`, `/checkout`, `/track`, `/admin/login`.

---

## Roadmap

**Post-launch P1**
- [ ] Replace Unsplash placeholder images with real product photography
- [ ] Add live PayPal credentials + go-live
- [ ] Verify Resend sending domain + add API key
- [ ] Move Stripe sandbox to live (claim account, live keys)
- [ ] Wire CJ Dropshipping (schema fields already present on `OrderLine`)

**Nice to have**
- [ ] Product reviews (moderated, tied to real orders)
- [ ] Customer accounts + wishlist
- [ ] "Which mic is right for me?" AI-powered quiz on home page
- [ ] International shipping tables
- [ ] Bundled-discount pricing rules

---

## License

Copyright © 2026 CLSX LLC (operating as CreatorMic Pro). All rights reserved.

## Support

Questions or bugs → support@creatormicpro.com or open an issue in this repository.
