from pymongo import MongoClient, ASCENDING, DESCENDING
from datetime import datetime
import os
import uuid

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
client = MongoClient(MONGO_URI)
db = client["finsutra_db"]

# Collections
users_col = db["users"]
clients_col = db["clients"]
trades_col = db["trades"]
positions_col = db["positions"]
subscriptions_col = db["subscriptions"]

def get_db():
    return db

def get_collection(name):
    return db[name]

def init_indexes():
    try:
        if "email_sparse_unique_idx" not in users_col.index_information():
            users_col.create_index(
                [('email', ASCENDING)],
                unique=True,
                sparse=True,
                name="email_sparse_unique_idx"
            )

        if "client_id_unique_idx" not in clients_col.index_information():
            clients_col.create_index(
                [('client_id', ASCENDING)],
                unique=True,
                sparse=True,
                name="client_id_unique_idx"
            )

        if not any(i != "_id_" for i in trades_col.index_information()):
            trades_col.create_index(
                [('client_id', ASCENDING), ('timestamp', DESCENDING)],
                name="trades_idx"
            )

        if not any(i != "_id_" for i in positions_col.index_information()):
            positions_col.create_index(
                [('client_id', ASCENDING), ('status', ASCENDING)],
                name="positions_idx"
            )

        print("✅ MongoDB indexes ready")

    except Exception as e:
        print(f"⚠️ Index init error: {e}")

def generate_client_code():
    return "FS" + uuid.uuid4().hex[:8].upper()

print("✅ MongoDB connected")
