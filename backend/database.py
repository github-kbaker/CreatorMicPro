import os
from motor.motor_asyncio import AsyncIOMotorClient

mongo_url = os.environ["MONGO_URL"]
_client = AsyncIOMotorClient(mongo_url)
db = _client[os.environ["DB_NAME"]]

# Existing collections
products = db.products
categories = db.categories
orders = db.orders
payment_transactions = db.payment_transactions
contacts = db.contacts
subscribers = db.subscribers
admins = db.admins
blog_posts = db.blog_posts
coupons = db.coupons

# Email + auth collections (new)
emails = db.emails                          # idempotency + delivery status log
email_events = db.email_events              # Resend webhook events
password_reset_tokens = db.password_reset_tokens
rate_limits = db.rate_limits
