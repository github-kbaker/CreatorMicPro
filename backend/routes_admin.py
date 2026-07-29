from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from auth import create_token, require_admin, verify_password
from database import admins, contacts, orders, subscribers
from models import AdminLoginIn, OrderUpdateIn

router = APIRouter(prefix="/api/admin")


@router.post("/login")
async def admin_login(payload: AdminLoginIn):
    user = await admins.find_one({"email": payload.email.lower()})
    if not user:
        # try case-insensitive fallback
        user = await admins.find_one({"email": payload.email})
    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(401, "Invalid credentials")
    token = create_token(user["email"])
    return {"token": token, "email": user["email"]}


@router.get("/me")
async def admin_me(admin=Depends(require_admin)):
    return {"email": admin["sub"], "role": admin.get("role")}


@router.get("/stats")
async def admin_stats(_=Depends(require_admin)):
    total_orders = await orders.count_documents({})
    paid_orders = await orders.count_documents({"payment_status": "paid"})
    total_contacts = await contacts.count_documents({})
    total_subs = await subscribers.count_documents({})

    pipe = [
        {"$match": {"payment_status": "paid"}},
        {"$group": {"_id": None, "revenue": {"$sum": "$total"}}},
    ]
    revenue = 0.0
    async for r in orders.aggregate(pipe):
        revenue = float(r.get("revenue") or 0)

    return {
        "total_orders": total_orders,
        "paid_orders": paid_orders,
        "total_contacts": total_contacts,
        "total_subscribers": total_subs,
        "revenue": round(revenue, 2),
    }


@router.get("/orders")
async def admin_orders(_=Depends(require_admin)):
    docs = await orders.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return docs


@router.put("/orders/{order_number}")
async def admin_update_order(order_number: str, payload: OrderUpdateIn, _=Depends(require_admin)):
    update = {k: v for k, v in payload.model_dump().items() if v is not None}
    update["updated_at"] = datetime.now(timezone.utc).isoformat()
    result = await orders.find_one_and_update(
        {"order_number": order_number},
        {"$set": update},
        return_document=True,
        projection={"_id": 0},
    )
    if not result:
        raise HTTPException(404, "Order not found")
    return result


@router.get("/contacts")
async def admin_contacts(_=Depends(require_admin)):
    docs = await contacts.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return docs


@router.get("/subscribers")
async def admin_subscribers(_=Depends(require_admin)):
    docs = await subscribers.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)
    return docs
