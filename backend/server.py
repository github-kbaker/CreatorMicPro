import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

from routes_admin import router as admin_router  # noqa: E402
from routes_catalog import router as catalog_router  # noqa: E402
from routes_checkout import router as checkout_router  # noqa: E402
from routes_misc import router as misc_router  # noqa: E402
from routes_webhooks import router as webhook_router  # noqa: E402
from security_headers import SecurityHeadersMiddleware  # noqa: E402
from seed_data import seed_all  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(title="CreatorMic Pro API", version="1.0.0")


@app.get("/api/")
async def api_root():
    return {"service": "CreatorMic Pro API", "status": "ok"}


@app.get("/api/health")
async def health():
    return {"status": "ok"}


app.include_router(catalog_router)
app.include_router(checkout_router)
app.include_router(misc_router)
app.include_router(admin_router)
app.include_router(webhook_router)

_default_origin_regex = r"https?://(localhost|127\.0\.0\.1)(:\d+)?|https://([\w\-]+\.)?(creatormicpro\.com|emergent\.host|emergentagent\.com)"
_explicit_origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip() and o.strip() != "*"]

app.add_middleware(SecurityHeadersMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=_explicit_origins,
    allow_origin_regex=None if _explicit_origins else _default_origin_regex,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def on_startup():
    try:
        await seed_all()
    except Exception:  # noqa: BLE001
        logger.exception("Seed failed")
