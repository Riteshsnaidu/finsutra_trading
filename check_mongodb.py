
import sys
sys.path.append('.')

print("🔍 Checking MongoDB connection...")

try:
    from flask_app.extensions import mongo

    print(f"MongoDB object: {mongo}")
    print(f"MongoDB db: {mongo.db if mongo else 'None'}")

    if mongo and mongo.db:
        # Test connection
        mongo.db.command('ping')
        print("✅ MongoDB connected!")

        # Check collections
        collections = mongo.db.list_collection_names()
        print(f"📊 Collections: {collections}")

        # Check users count
        users_count = mongo.db.users.count_documents({})
        print(f"👤 Users count: {users_count}")

        # Check clients count
        clients_count = mongo.db.clients.count_documents({})
        print(f"💼 Clients count: {clients_count}")
    else:
        print("❌ MongoDB not connected!")

except Exception as e:
    print(f"❌ Error: {e}")
    import traceback
    traceback.print_exc()
