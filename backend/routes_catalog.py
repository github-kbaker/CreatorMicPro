from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException

from auth import require_admin
from database import blog_posts, categories, products
from models import BlogPostIn, ProductIn

router = APIRouter(prefix="/api")


def _clean(doc: dict) -> dict:
    doc.pop("_id", None)
    return doc


# ---------- categories ----------
@router.get("/categories")
async def list_categories():
    docs = await categories.find({}, {"_id": 0}).to_list(100)
    return docs


# ---------- products ----------
@router.get("/products")
async def list_products(
    category: Optional[str] = None,
    featured: Optional[bool] = None,
    q: Optional[str] = None,
    limit: int = 100,
):
    query: dict = {}
    if category:
        query["category"] = category
    if featured is not None:
        query["featured"] = featured
    if q:
        query["$or"] = [
            {"name": {"$regex": q, "$options": "i"}},
            {"short_description": {"$regex": q, "$options": "i"}},
            {"description": {"$regex": q, "$options": "i"}},
        ]
    docs = await products.find(query, {"_id": 0}).to_list(limit)
    return docs


@router.get("/products/{handle}")
async def get_product(handle: str):
    doc = await products.find_one({"handle": handle}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Product not found")
    return doc


@router.post("/admin/products", dependencies=[Depends(require_admin)])
async def create_product(payload: ProductIn):
    from models import Product

    doc = Product(**payload.model_dump()).model_dump()
    existing = await products.find_one({"handle": doc["handle"]})
    if existing:
        raise HTTPException(400, "Handle already exists")
    await products.insert_one(doc)
    return _clean(doc)


@router.put("/admin/products/{handle}", dependencies=[Depends(require_admin)])
async def update_product(handle: str, payload: ProductIn):
    update = payload.model_dump()
    result = await products.find_one_and_update(
        {"handle": handle},
        {"$set": update},
        return_document=True,
        projection={"_id": 0},
    )
    if not result:
        raise HTTPException(404, "Product not found")
    return result


@router.delete("/admin/products/{handle}", dependencies=[Depends(require_admin)])
async def delete_product(handle: str):
    r = await products.delete_one({"handle": handle})
    if r.deleted_count == 0:
        raise HTTPException(404, "Product not found")
    return {"deleted": True}


# ---------- blog ----------
@router.get("/blog")
async def list_blog():
    docs = await blog_posts.find({}, {"_id": 0}).sort("created_at", -1).to_list(100)
    return docs


@router.get("/blog/{slug}")
async def get_post(slug: str):
    doc = await blog_posts.find_one({"slug": slug}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Post not found")
    return doc


@router.post("/admin/blog", dependencies=[Depends(require_admin)])
async def create_post(payload: BlogPostIn):
    import uuid
    from datetime import datetime, timezone

    doc = {
        "id": str(uuid.uuid4()),
        **payload.model_dump(),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await blog_posts.insert_one(doc)
    return _clean(doc)
