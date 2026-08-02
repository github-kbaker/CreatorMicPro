"""Idempotent seeding for categories, products, admin user, and demo blog posts."""
import logging
import os
import uuid
from datetime import datetime, timezone

from auth import hash_password
from database import admins, blog_posts, categories, products

logger = logging.getLogger(__name__)


CATEGORIES = [
    {
        "slug": "wireless-lavalier",
        "name": "Wireless Lavalier Microphones",
        "description": "Clip-on wireless mics with rock-solid range for creators on the move.",
        "image": "/products/wireless-lavalier.webp",
        "image_alt": "Wireless Lavalier Microphone for creators",
    },
    {
        "slug": "usb-c-microphones",
        "name": "USB-C Microphones",
        "description": "Plug-and-play studio quality for Android phones, iPads, and laptops.",
        "image": "/products/usb-c.webp",
        "image_alt": "USB-C Wireless Microphone Charging Kit",
    },
    {
        "slug": "lightning-microphones",
        "name": "Lightning-Compatible Microphones",
        "description": "MFi-certified microphones purpose-built for iPhone creators.",
        "image": "/products/lightning.webp",
        "image_alt": "Lightning-Compatible Wireless Microphone Kit",
    },
    {
        "slug": "microphone-adapters",
        "name": "Microphone Adapters",
        "description": "USB-C, Lightning, and TRS/TRRS adapters that just work.",
        "image": "https://images.unsplash.com/photo-1609081219090-a6d81d3085bf?crop=entropy&cs=srgb&fm=jpg&q=85&w=1200",
    },
    {
        "slug": "mobile-audio-accessories",
        "name": "Mobile Audio Accessories",
        "description": "Windshields, mounts, cables and everything else you need on set.",
        "image": "https://images.unsplash.com/photo-1519508234439-4f23643125c1?crop=entropy&cs=srgb&fm=jpg&q=85&w=1200",
    },
    {
        "slug": "creator-bundles",
        "name": "Creator Bundles",
        "description": "Curated kits that get you rolling in minutes — save more when you buy the set.",
        "image": "https://images.unsplash.com/photo-1559523161-0fc0d8b38a7a?crop=entropy&cs=srgb&fm=jpg&q=85&w=1200",
    },
]


def _p(handle, name, cat, price, compare_at, imgs, short, desc, features, specs, box, compat, variants, badge=None, featured=False, rating=4.8, reviews=0):
    return {
        "id": str(uuid.uuid4()),
        "handle": handle,
        "name": name,
        "short_description": short,
        "description": desc,
        "category": cat,
        "images": imgs,
        "features": features,
        "specs": specs,
        "what_in_box": box,
        "compatible_with": compat,
        "variants": variants,
        "base_price": price,
        "compare_at_price": compare_at,
        "badge": badge,
        "featured": featured,
        "rating": rating,
        "review_count": reviews,
        "tax_code": "txcd_99999999",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


PRODUCTS = [
    _p(
        "creatormic-pro-wireless-duo",
        "CreatorMic Pro Wireless Duo",
        "wireless-lavalier",
        129.00,
        169.00,
        [
            "https://images.unsplash.com/photo-1702351002798-6ccc7598494a?crop=entropy&cs=srgb&fm=jpg&q=85&w=1600",
            "https://images.unsplash.com/photo-1521424159246-e4a66f267e4b?crop=entropy&cs=srgb&fm=jpg&q=85&w=1600",
            "https://images.unsplash.com/photo-1589903308904-1010c2294adc?crop=entropy&cs=srgb&fm=jpg&q=85&w=1600",
        ],
        "Dual-channel wireless lavalier system with 60m range and built-in noise cancellation.",
        "The CreatorMic Pro Wireless Duo delivers broadcast-grade wireless audio in a pocketable package. Two transmitters and one receiver let you record interviews, dialogue, and vlogs with zero setup. 60m line-of-sight range, environmental noise cancellation, and 32-bit float safety recording make it the last mic kit you will need.",
        [
            "60m line-of-sight range",
            "Intelligent noise cancellation",
            "32-bit float internal recording",
            "8h battery per transmitter (24h with charge case)",
            "USB-C, Lightning and 3.5mm outputs",
        ],
        [
            {"label": "Range", "value": "60m line of sight"},
            {"label": "Battery", "value": "8h + 16h in case"},
            {"label": "Frequency", "value": "2.4GHz"},
            {"label": "Sample rate", "value": "48kHz / 24-bit"},
            {"label": "Latency", "value": "<20ms"},
        ],
        ["2× Transmitter", "1× Receiver", "USB-C, Lightning & TRS adapters", "Charging case", "Windshields", "Travel pouch"],
        ["iPhone", "Android (USB-C)", "iPad", "DSLR / Mirrorless", "Mac / PC"],
        [
            {"sku": "CMP-DUO-BLK", "name": "Black", "price": 129.00, "compare_at_price": 169.00, "stock": 250},
            {"sku": "CMP-DUO-WHT", "name": "Arctic White", "price": 129.00, "compare_at_price": 169.00, "stock": 180},
        ],
        badge="Best Seller",
        featured=True,
        rating=4.9,
        reviews=1284,
    ),
    _p(
        "creatormic-solo-wireless",
        "CreatorMic Solo Wireless",
        "wireless-lavalier",
        79.00,
        99.00,
        [
            "https://images.unsplash.com/photo-1521424159246-e4a66f267e4b?crop=entropy&cs=srgb&fm=jpg&q=85&w=1600",
            "https://images.unsplash.com/photo-1702351002798-6ccc7598494a?crop=entropy&cs=srgb&fm=jpg&q=85&w=1600",
        ],
        "Single-channel wireless lavalier for solo creators. Ultra-light, ultra-simple.",
        "Everything you need for solo shoots and TikToks. Plug the receiver in, clip the mic on, hit record. No apps. No settings. Just clean audio.",
        [
            "40m range",
            "One-tap noise reduction",
            "6h battery",
            "Weighs just 7g",
            "Works with any phone or camera",
        ],
        [
            {"label": "Range", "value": "40m line of sight"},
            {"label": "Battery", "value": "6h continuous"},
            {"label": "Weight", "value": "7g transmitter"},
            {"label": "Charging", "value": "USB-C"},
        ],
        ["1× Transmitter", "1× Receiver", "USB-C / Lightning / TRS adapters", "Windshield", "USB-C cable"],
        ["iPhone", "Android", "iPad", "DSLR"],
        [
            {"sku": "CMP-SOLO-USBC", "name": "USB-C Receiver", "price": 79.00, "compare_at_price": 99.00, "stock": 320},
            {"sku": "CMP-SOLO-LTN", "name": "Lightning Receiver", "price": 79.00, "compare_at_price": 99.00, "stock": 210},
        ],
        badge="New",
        featured=True,
        rating=4.8,
        reviews=612,
    ),
    _p(
        "creatormic-studio-usbc",
        "CreatorMic Studio USB-C",
        "usb-c-microphones",
        119.00,
        149.00,
        [
            "https://images.unsplash.com/photo-1589903308904-1010c2294adc?crop=entropy&cs=srgb&fm=jpg&q=85&w=1600",
            "https://images.unsplash.com/photo-1519508234439-4f23643125c1?crop=entropy&cs=srgb&fm=jpg&q=85&w=1600",
        ],
        "Studio-grade USB-C condenser with zero-latency monitoring and cardioid pickup.",
        "Purpose-built for streamers, podcasters, and voice-over artists. A tight cardioid pattern rejects room noise while capturing every nuance of your voice. Zero-latency monitoring through the built-in 3.5mm jack.",
        [
            "24-bit / 96kHz USB-C audio",
            "Cardioid condenser capsule",
            "Zero-latency 3.5mm monitor",
            "Mute button with LED",
            "Desktop stand + shock mount",
        ],
        [
            {"label": "Polar pattern", "value": "Cardioid"},
            {"label": "Sample rate", "value": "96kHz / 24-bit"},
            {"label": "Connectivity", "value": "USB-C"},
            {"label": "Frequency response", "value": "20Hz–20kHz"},
        ],
        ["1× Studio USB-C Mic", "1× Desk stand", "1× Shock mount", "1× 2m USB-C cable"],
        ["Mac", "Windows", "iPad", "Android"],
        [
            {"sku": "CMP-STUDIO-BLK", "name": "Black", "price": 119.00, "compare_at_price": 149.00, "stock": 140},
        ],
        featured=True,
        rating=4.8,
        reviews=418,
    ),
    _p(
        "creatormic-lightning-pro",
        "CreatorMic Lightning Pro",
        "lightning-microphones",
        69.00,
        89.00,
        [
            "https://images.unsplash.com/photo-1609081219090-a6d81d3085bf?crop=entropy&cs=srgb&fm=jpg&q=85&w=1600",
        ],
        "MFi-certified Lightning microphone for iPhone journalists and vloggers.",
        "The Lightning Pro plugs straight into your iPhone with no adapters, no hassles. Fully MFi-certified so it works with every iOS recording app on the App Store.",
        [
            "MFi certified",
            "Cardioid capsule",
            "Furry windshield included",
            "Cold-shoe mount for cameras",
        ],
        [
            {"label": "Connector", "value": "Lightning"},
            {"label": "Polar pattern", "value": "Cardioid"},
            {"label": "Sample rate", "value": "48kHz / 24-bit"},
        ],
        ["1× Lightning Mic", "1× Furry windshield", "1× Cold-shoe mount"],
        ["iPhone (Lightning)", "iPad (Lightning)"],
        [
            {"sku": "CMP-LTN-PRO", "name": "Standard", "price": 69.00, "compare_at_price": 89.00, "stock": 200},
        ],
        rating=4.7,
        reviews=289,
    ),
    _p(
        "usbc-lightning-adapter",
        "USB-C to Lightning Audio Adapter",
        "microphone-adapters",
        19.00,
        29.00,
        [
            "https://images.unsplash.com/photo-1609081219090-a6d81d3085bf?crop=entropy&cs=srgb&fm=jpg&q=85&w=1600",
        ],
        "Reliable MFi-certified adapter for connecting USB-C microphones to Lightning iPhones.",
        "Bridge the connector gap. Ultra-durable braided cable, fully MFi certified, tested with every CreatorMic microphone and most third-party USB-C mics.",
        [
            "MFi certified",
            "Braided nylon cable",
            "Plug and play — no drivers",
        ],
        [
            {"label": "Input", "value": "USB-C female"},
            {"label": "Output", "value": "Lightning male"},
            {"label": "Length", "value": "15cm"},
        ],
        ["1× USB-C to Lightning adapter"],
        ["iPhone (Lightning)"],
        [
            {"sku": "CMP-ADP-USBC-LTN", "name": "Standard", "price": 19.00, "compare_at_price": 29.00, "stock": 500},
        ],
        rating=4.6,
        reviews=1102,
    ),
    _p(
        "trrs-camera-adapter",
        "TRRS to TRS Camera Adapter",
        "microphone-adapters",
        14.00,
        None,
        [
            "https://images.unsplash.com/photo-1519508234439-4f23643125c1?crop=entropy&cs=srgb&fm=jpg&q=85&w=1600",
        ],
        "Connect any 3.5mm smartphone mic to your DSLR or mirrorless camera.",
        "TRRS to TRS adapter that converts phone-style mic connectors to camera-friendly TRS. Sturdy build, gold-plated contacts.",
        [
            "Gold-plated contacts",
            "Zero signal loss",
            "Sturdy aluminum housing",
        ],
        [
            {"label": "Input", "value": "3.5mm TRRS female"},
            {"label": "Output", "value": "3.5mm TRS male"},
        ],
        ["1× TRRS to TRS adapter"],
        ["DSLR", "Mirrorless", "Camcorder"],
        [
            {"sku": "CMP-ADP-TRRS-TRS", "name": "Standard", "price": 14.00, "compare_at_price": None, "stock": 700},
        ],
        rating=4.7,
        reviews=488,
    ),
    _p(
        "furry-windshield-pack",
        "Furry Windshield 3-Pack",
        "mobile-audio-accessories",
        24.00,
        34.00,
        [
            "https://images.unsplash.com/photo-1519508234439-4f23643125c1?crop=entropy&cs=srgb&fm=jpg&q=85&w=1600",
        ],
        "Cut wind noise outdoors with 3 premium dead-cat windshields.",
        "Rode-quality dead-cats sized for every CreatorMic transmitter and most third-party wireless mics.",
        [
            "Fits all CreatorMic mics",
            "Reduces wind noise by up to 25dB",
            "Reusable — machine washable",
        ],
        [
            {"label": "Quantity", "value": "3 pack"},
        ],
        ["3× Furry windshields"],
        ["All wireless lavalier mics"],
        [
            {"sku": "CMP-WIND-3", "name": "Black", "price": 24.00, "compare_at_price": 34.00, "stock": 400},
        ],
        rating=4.9,
        reviews=201,
    ),
    _p(
        "creator-starter-bundle",
        "Creator Starter Bundle",
        "creator-bundles",
        149.00,
        199.00,
        [
            "https://images.unsplash.com/photo-1559523161-0fc0d8b38a7a?crop=entropy&cs=srgb&fm=jpg&q=85&w=1600",
            "https://images.unsplash.com/photo-1702351002798-6ccc7598494a?crop=entropy&cs=srgb&fm=jpg&q=85&w=1600",
        ],
        "Everything a new creator needs — CreatorMic Solo + adapters + windshields.",
        "Save $50 vs buying individually. Includes the CreatorMic Solo Wireless, a USB-C to Lightning adapter, a 3-pack of furry windshields, and a compact travel case.",
        [
            "Save $50 vs buying separately",
            "Ready in under a minute",
            "Works on iPhone, Android, and cameras",
        ],
        [
            {"label": "Includes", "value": "3 products + case"},
        ],
        ["1× CreatorMic Solo Wireless", "1× USB-C to Lightning adapter", "3× Furry windshields", "1× Travel case"],
        ["iPhone", "Android", "DSLR / Mirrorless"],
        [
            {"sku": "CMP-BUNDLE-STARTER", "name": "Standard", "price": 149.00, "compare_at_price": 199.00, "stock": 120},
        ],
        badge="Save $50",
        featured=True,
        rating=4.9,
        reviews=356,
    ),
    _p(
        "creator-pro-bundle",
        "Creator Pro Bundle",
        "creator-bundles",
        229.00,
        299.00,
        [
            "https://images.unsplash.com/photo-1559523161-0fc0d8b38a7a?crop=entropy&cs=srgb&fm=jpg&q=85&w=1600",
            "https://images.unsplash.com/photo-1589903308904-1010c2294adc?crop=entropy&cs=srgb&fm=jpg&q=85&w=1600",
        ],
        "Interview-ready kit — CreatorMic Duo + Studio USB-C + accessories.",
        "The kit we use to shoot every video on this site. CreatorMic Pro Wireless Duo for on-camera and interviews, plus the CreatorMic Studio USB-C for voiceover and podcasts. All in one travel-friendly case.",
        [
            "Save $70 vs buying separately",
            "Everything you need for video + podcasts",
        ],
        [
            {"label": "Includes", "value": "5 products + case"},
        ],
        ["1× CreatorMic Pro Wireless Duo", "1× CreatorMic Studio USB-C", "1× USB-C to Lightning adapter", "1× 3-pack windshields", "1× Travel case"],
        ["iPhone", "Android", "DSLR / Mirrorless", "Mac / PC"],
        [
            {"sku": "CMP-BUNDLE-PRO", "name": "Standard", "price": 229.00, "compare_at_price": 299.00, "stock": 80},
        ],
        badge="Save $70",
        featured=True,
        rating=4.9,
        reviews=142,
    ),
]


BLOG_POSTS = [
    {
        "id": str(uuid.uuid4()),
        "slug": "how-to-record-clear-audio-on-iphone",
        "title": "How to record broadcast-quality audio on your iPhone (in 2 minutes)",
        "excerpt": "The 3 settings and 1 accessory that separate amateur voice memos from pro voiceover.",
        "body": "Recording pro-quality audio on your iPhone is easier than you think. Here is our 2-minute setup that hundreds of creators use daily...\n\n1. Use a lavalier mic — the closer the mic, the better the sound.\n2. Record in a quiet room with soft surfaces.\n3. Monitor with wired earbuds so you catch problems live.\n4. Enable 32-bit float recording on supported apps.",
        "cover_image": "https://images.unsplash.com/photo-1673767298248-b128f17f89af?crop=entropy&cs=srgb&fm=jpg&q=85&w=1600",
        "author": "CreatorMic Pro Team",
        "tags": ["iPhone", "Tutorial", "Audio"],
        "created_at": datetime.now(timezone.utc).isoformat(),
    },
    {
        "id": str(uuid.uuid4()),
        "slug": "wireless-vs-wired-microphones",
        "title": "Wireless vs wired microphones: which one should you buy in 2026?",
        "excerpt": "Wireless has finally caught up with wired in quality. Here is when each still wins.",
        "body": "For years the answer was easy: wired mics sound better. In 2026, wireless has caught up in every meaningful way. Here is our full breakdown...",
        "cover_image": "https://images.unsplash.com/photo-1559523161-0fc0d8b38a7a?crop=entropy&cs=srgb&fm=jpg&q=85&w=1600",
        "author": "CreatorMic Pro Team",
        "tags": ["Buying Guide", "Comparison"],
        "created_at": datetime.now(timezone.utc).isoformat(),
    },
    {
        "id": str(uuid.uuid4()),
        "slug": "podcast-setup-under-300",
        "title": "The perfect podcast setup for under $300",
        "excerpt": "Two mics, one interface, zero regrets. Here is the exact gear our podcast uses.",
        "body": "Starting a podcast used to cost thousands. Not anymore. Here is a full studio setup for less than $300...",
        "cover_image": "https://images.unsplash.com/photo-1589903308904-1010c2294adc?crop=entropy&cs=srgb&fm=jpg&q=85&w=1600",
        "author": "CreatorMic Pro Team",
        "tags": ["Podcasting", "Gear"],
        "created_at": datetime.now(timezone.utc).isoformat(),
    },
]


async def seed_all() -> None:
    # Categories — force-update image + alt on the three product-photo cards so
    # asset-refresh changes take effect on existing databases (setOnInsert alone
    # would only apply on the initial seed).
    _FORCE_UPDATE_SLUGS = {"wireless-lavalier", "usb-c-microphones", "lightning-microphones"}
    for c in CATEGORIES:
        if c["slug"] in _FORCE_UPDATE_SLUGS:
            await categories.update_one(
                {"slug": c["slug"]},
                {
                    "$set": {"image": c["image"], "image_alt": c.get("image_alt"), "name": c["name"], "description": c["description"]},
                    "$setOnInsert": {"id": str(uuid.uuid4()), "slug": c["slug"]},
                },
                upsert=True,
            )
        else:
            await categories.update_one({"slug": c["slug"]}, {"$setOnInsert": {"id": str(uuid.uuid4()), **c}}, upsert=True)

    # Products
    for p in PRODUCTS:
        await products.update_one({"handle": p["handle"]}, {"$setOnInsert": p}, upsert=True)

    # Blog
    for b in BLOG_POSTS:
        await blog_posts.update_one({"slug": b["slug"]}, {"$setOnInsert": b}, upsert=True)

    # Admin
    admin_email = os.environ["ADMIN_EMAIL"]
    admin_password = os.environ["ADMIN_PASSWORD"]
    existing = await admins.find_one({"email": admin_email})
    if not existing:
        await admins.insert_one(
            {
                "id": str(uuid.uuid4()),
                "email": admin_email,
                "password_hash": hash_password(admin_password),
                "role": "admin",
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        logger.info("Seeded admin user %s", admin_email)
    else:
        # keep hash in sync with the current env password so login is deterministic across restarts
        await admins.update_one(
            {"email": admin_email},
            {"$set": {"password_hash": hash_password(admin_password)}},
        )
    logger.info("Seeding complete")
