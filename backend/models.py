from datetime import datetime, timezone
from typing import List, Optional
from pydantic import BaseModel, Field, EmailStr, ConfigDict
import uuid


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ProductVariant(BaseModel):
    sku: str
    name: str  # e.g. "Single", "Dual", "Black"
    price: float
    compare_at_price: Optional[float] = None
    stock: int = 100
    supplier_sku: Optional[str] = None
    supplier_product_id: Optional[str] = None
    cost: Optional[float] = None


class Product(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    handle: str  # url slug
    name: str
    short_description: str
    description: str
    category: str  # matches Category.slug
    images: List[str] = []
    features: List[str] = []
    specs: List[dict] = []  # [{"label": "Range", "value": "60m"}]
    what_in_box: List[str] = []
    compatible_with: List[str] = []
    variants: List[ProductVariant] = []
    base_price: float
    compare_at_price: Optional[float] = None
    badge: Optional[str] = None  # e.g. "Best Seller", "New"
    featured: bool = False
    rating: float = 4.8
    review_count: int = 0
    tax_code: str = "txcd_99999999"  # physical goods
    created_at: str = Field(default_factory=_now_iso)


class ProductIn(BaseModel):
    handle: str
    name: str
    short_description: str
    description: str
    category: str
    images: List[str] = []
    features: List[str] = []
    specs: List[dict] = []
    what_in_box: List[str] = []
    compatible_with: List[str] = []
    variants: List[ProductVariant] = []
    base_price: float
    compare_at_price: Optional[float] = None
    badge: Optional[str] = None
    featured: bool = False


class Category(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    slug: str
    name: str
    description: str
    image: str


class CartLineIn(BaseModel):
    product_id: str
    variant_sku: str
    quantity: int = Field(1, ge=1, le=50)


class OrderAddress(BaseModel):
    full_name: str
    email: EmailStr
    phone: Optional[str] = None
    line1: str
    line2: Optional[str] = None
    city: str
    state: str
    postal_code: str
    country: str = "US"


class OrderLine(BaseModel):
    product_id: str
    product_name: str
    variant_sku: str
    variant_name: str
    image: Optional[str] = None
    unit_price: float
    quantity: int
    line_total: float
    supplier_sku: Optional[str] = None
    supplier_product_id: Optional[str] = None
    cost: Optional[float] = None


class Order(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    order_number: str  # short readable ID
    email: EmailStr
    lines: List[OrderLine]
    subtotal: float
    shipping_total: float = 0.0
    tax_total: float = 0.0
    discount_total: float = 0.0
    total: float
    currency: str = "usd"
    coupon_code: Optional[str] = None
    shipping_address: Optional[OrderAddress] = None
    billing_address: Optional[OrderAddress] = None
    payment_provider: str = "stripe"  # stripe | paypal
    payment_status: str = "pending"  # pending | paid | refunded | failed
    fulfillment_status: str = "unfulfilled"  # unfulfilled | processing | shipped | delivered | cancelled
    tracking_number: Optional[str] = None
    shipping_carrier: Optional[str] = None
    stripe_session_id: Optional[str] = None
    paypal_order_id: Optional[str] = None
    notes: Optional[str] = None
    created_at: str = Field(default_factory=_now_iso)
    updated_at: str = Field(default_factory=_now_iso)


class CheckoutRequest(BaseModel):
    items: List[CartLineIn]
    email: EmailStr
    origin_url: str
    coupon_code: Optional[str] = None
    provider: str = "stripe"  # stripe | paypal


class ContactMessageIn(BaseModel):
    name: str
    email: EmailStr
    subject: Optional[str] = None
    message: str
    source_page: Optional[str] = None


class SubscribeIn(BaseModel):
    email: EmailStr


class AdminLoginIn(BaseModel):
    email: EmailStr
    password: str


class OrderUpdateIn(BaseModel):
    fulfillment_status: Optional[str] = None
    tracking_number: Optional[str] = None
    shipping_carrier: Optional[str] = None
    notes: Optional[str] = None


class RefundIn(BaseModel):
    amount: float
    reason: Optional[str] = None


class PasswordResetRequestIn(BaseModel):
    email: EmailStr


class PasswordResetConfirmIn(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


class CouponIn(BaseModel):
    code: str
    discount_type: str = "percent"  # percent | fixed
    amount: float
    active: bool = True
    min_subtotal: float = 0.0


class BlogPostIn(BaseModel):
    slug: str
    title: str
    excerpt: str
    body: str
    cover_image: str
    author: str = "CreatorMic Pro Team"
    tags: List[str] = []
