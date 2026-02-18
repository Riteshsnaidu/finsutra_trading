
from flask import request, session
from pymongo import MongoClient
import os
from datetime import datetime

# MongoDB connection
mongo_client = MongoClient(os.getenv('MONGO_URI', 'mongodb://localhost:27017/'))
db = mongo_client[os.getenv('DATABASE_NAME', 'finsutra_trading')]

def auto_save_data(collection_name, data, user_id=None):
    '''Save data to MongoDB with timestamp'''
    if user_id is None:
        user_id = session.get('user_id')

    if not user_id:
        return False

    # Add metadata
    data['_user_id'] = user_id
    data['_last_updated'] = datetime.utcnow()

    # Save to MongoDB
    try:
        db[collection_name].update_one(
            {'_user_id': user_id},
            {'$set': data},
            upsert=True
        )
        return True
    except Exception as e:
        print(f"Auto-save error: {e}")
        return False

def get_user_data(collection_name, user_id=None):
    '''Retrieve user data from MongoDB'''
    if user_id is None:
        user_id = session.get('user_id')

    if not user_id:
        return None

    return db[collection_name].find_one({'_user_id': user_id})

# Collections for different data types
COLLECTIONS = {
    'user_profile': 'user_profiles',
    'risk_profile': 'risk_profiles',
    'virtual_trades': 'virtual_trades',
    'real_trades': 'real_trades',
    'subscriptions': 'subscriptions',
    'payments': 'payments'
}
