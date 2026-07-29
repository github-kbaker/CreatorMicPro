import os
from motor.motor_asyncio import AsyncIOMotorClient

mongo_url = os.environ["MONGO_URL"]
_client = AsyncIOMotorClient(mongo_url)
db = _client[os.environ["DB_NAME"]]

# Collections
products = db.products
categories = db.categories
orders = db.orders
payment_transactions = db.payment_transactions
contacts = db.contacts
subscribers = db.subscribers
admins = db.admins
blog_posts = db.blog_posts
coupons = db.coupons
