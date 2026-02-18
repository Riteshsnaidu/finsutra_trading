import pymongo
from pymongo import MongoClient, ASCENDING, DESCENDING
from pymongo.errors import ConnectionFailure, OperationFailure, ServerSelectionTimeoutError
from datetime import datetime
import os
import logging
from typing import Optional, Dict, List

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def get_db(retry_count: int = 3, retry_delay: float = 1.0) -> Optional[MongoClient]:
    """MongoDB connection getter with retry mechanism"""
    MONGO_URI = os.getenv('MONGO_URI', 'mongodb://localhost:27017/')

    # Add connection options for better reliability
    connection_options = {
        'serverSelectionTimeoutMS': 5000,  # 5 seconds timeout
        'connectTimeoutMS': 10000,  # 10 seconds connection timeout
        'socketTimeoutMS': 45000,  # 45 seconds socket timeout
        'maxPoolSize': 50,  # Maximum connections in pool
        'minPoolSize': 10,  # Minimum connections in pool
        'maxIdleTimeMS': 30000,  # Close idle connections after 30 seconds
        'retryWrites': True,  # Enable retryable writes
        'w': 'majority'  # Write concern
    }

    for attempt in range(retry_count):
        try:
            logger.info(f"Attempting MongoDB connection (Attempt {attempt + 1}/{retry_count})...")

            # Parse URI and add options
            if '?' in MONGO_URI:
                client = MongoClient(MONGO_URI, **connection_options)
            else:
                client = MongoClient(MONGO_URI, **connection_options)

            # Test connection
            client.admin.command('ping')

            # Get database
            db_name = os.getenv('MONGO_DB_NAME', 'finsutra_trading')
            db = client[db_name]

            logger.info(f"✅ MongoDB connected successfully to database: {db_name}")

            # Log connection info
            server_info = client.server_info()
            logger.info(f"MongoDB Version: {server_info.get('version', 'Unknown')}")
            logger.info(f"Host: {client.address[0]}:{client.address[1]}")

            return db

        except ServerSelectionTimeoutError as e:
            logger.warning(f"⚠️ MongoDB server selection timeout (Attempt {attempt + 1}): {e}")
            if attempt < retry_count - 1:
                import time
                time.sleep(retry_delay)
                retry_delay *= 2  # Exponential backoff
            continue

        except ConnectionFailure as e:
            logger.error(f"❌ MongoDB connection failed (Attempt {attempt + 1}): {e}")
            if attempt < retry_count - 1:
                import time
                time.sleep(retry_delay)
                retry_delay *= 2
            continue

        except Exception as e:
            logger.error(f"❌ Unexpected MongoDB connection error: {e}")
            break

    logger.error("❌ Failed to establish MongoDB connection after all retries")
    return None

def init_db(db_name: str = None) -> Optional[MongoClient]:
    """
    Initialize database with collections, indexes, and validation schemas
    """
    try:
        # Get database connection
        db = get_db()

        if db is None:
            logger.error("❌ Cannot initialize database: No connection")
            return None

        # If custom db_name provided, use it
        if db_name:
            db = db.client[db_name]
            logger.info(f"Using custom database: {db_name}")

        # Collections configuration
        collections_config = {
            'users': {
                'indexes': [
                    [('email', ASCENDING), {'unique': True, 'sparse': True}],
                    [('username', ASCENDING), {'unique': True, 'sparse': True}],
                    [('created_at', DESCENDING)],
                    [('role', ASCENDING), ('status', ASCENDING)],
                    [('last_login', DESCENDING)]
                ],
                'validation': {
                    'validator': {
                        '$jsonSchema': {
                            'bsonType': 'object',
                            'required': ['email', 'username', 'created_at'],
                            'properties': {
                                'email': {
                                    'bsonType': 'string',
                                    'pattern': '^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,}$'
                                },
                                'username': {
                                    'bsonType': 'string',
                                    'minLength': 3,
                                    'maxLength': 50
                                },
                                'role': {
                                    'enum': ['user', 'trader', 'admin', 'master']
                                },
                                'status': {
                                    'enum': ['active', 'inactive', 'suspended', 'pending']
                                }
                            }
                        }
                    },
                    'validationLevel': 'moderate',
                    'validationAction': 'warn'
                }
            },

            'clients': {
                'indexes': [
                    [('client_id', ASCENDING), {'unique': True}],
                    [('master_id', ASCENDING)],
                    [('status', ASCENDING)],
                    [('created_at', DESCENDING)],
                    [('last_updated', DESCENDING)],
                    [('broker', ASCENDING), ('account_id', ASCENDING)]
                ],
                'validation': {
                    'validator': {
                        '$jsonSchema': {
                            'bsonType': 'object',
                            'required': ['client_id', 'master_id', 'created_at'],
                            'properties': {
                                'client_id': {
                                    'bsonType': 'string',
                                    'pattern': '^CLIENT_[A-Z0-9]{8}$'
                                },
                                'master_id': {
                                    'bsonType': 'string'
                                },
                                'status': {
                                    'enum': ['active', 'inactive', 'closed', 'suspended']
                                }
                            }
                        }
                    }
                }
            },

            'trades': {
                'indexes': [
                    [('trade_id', ASCENDING), {'unique': True}],
                    [('client_id', ASCENDING), ('timestamp', DESCENDING)],
                    [('instrument', ASCENDING)],
                    [('trade_type', ASCENDING)],
                    [('status', ASCENDING)],
                    [('profit_loss', DESCENDING)],
                    [('broker_order_id', ASCENDING), {'unique': True, 'sparse': True}],
                    [('strategy', ASCENDING), ('timestamp', DESCENDING)]
                ],
                'validation': {
                    'validator': {
                        '$jsonSchema': {
                            'bsonType': 'object',
                            'required': ['trade_id', 'client_id', 'instrument', 'trade_type', 'quantity', 'timestamp'],
                            'properties': {
                                'trade_id': {
                                    'bsonType': 'string',
                                    'pattern': '^TRADE_[A-Z0-9]{12}$'
                                },
                                'quantity': {
                                    'bsonType': 'int',
                                    'minimum': 1
                                },
                                'price': {
                                    'bsonType': 'double',
                                    'minimum': 0
                                },
                                'trade_type': {
                                    'enum': ['buy', 'sell', 'cover', 'short']
                                },
                                'status': {
                                    'enum': ['executed', 'pending', 'cancelled', 'rejected']
                                }
                            }
                        }
                    }
                }
            },

            'positions': {
                'indexes': [
                    [('position_id', ASCENDING), {'unique': True}],
                    [('client_id', ASCENDING), ('status', ASCENDING)],
                    [('instrument', ASCENDING)],
                    [('created_at', DESCENDING)],
                    [('pnl', DESCENDING)],
                    [('master_id', ASCENDING), ('status', ASCENDING)]
                ],
                'validation': {
                    'validator': {
                        '$jsonSchema': {
                            'bsonType': 'object',
                            'required': ['position_id', 'client_id', 'instrument', 'quantity', 'status'],
                            'properties': {
                                'position_id': {
                                    'bsonType': 'string',
                                    'pattern': '^POS_[A-Z0-9]{12}$'
                                },
                                'quantity': {
                                    'bsonType': 'int'
                                },
                                'status': {
                                    'enum': ['open', 'closed', 'pending_close']
                                },
                                'pnl': {
                                    'bsonType': 'double'
                                }
                            }
                        }
                    }
                }
            },

            'subscriptions': {
                'indexes': [
                    [('subscription_id', ASCENDING), {'unique': True}],
                    [('client_id', ASCENDING)],
                    [('plan_type', ASCENDING)],
                    [('status', ASCENDING)],
                    [('expiry_date', ASCENDING)],
                    [('created_at', DESCENDING)]
                ]
            },

            'instruments': {
                'indexes': [
                    [('symbol', ASCENDING), {'unique': True}],
                    [('exchange', ASCENDING), ('symbol', ASCENDING)],
                    [('type', ASCENDING)],
                    [('last_updated', DESCENDING)],
                    [('status', ASCENDING)]
                ]
            },

            'logs': {
                'indexes': [
                    [('timestamp', DESCENDING)],
                    [('level', ASCENDING), ('timestamp', DESCENDING)],
                    [('module', ASCENDING), ('timestamp', DESCENDING)],
                    [('client_id', ASCENDING), ('timestamp', DESCENDING)]
                ],
                'capped': True,
                'size': 10000000,  # 10MB capped collection
                'max': 100000  # Max documents
            },

            'audit_trail': {
                'indexes': [
                    [('timestamp', DESCENDING)],
                    [('user_id', ASCENDING), ('timestamp', DESCENDING)],
                    [('action', ASCENDING), ('timestamp', DESCENDING)],
                    [('entity_type', ASCENDING), ('entity_id', ASCENDING)]
                ]
            },

            'system_config': {
                'indexes': [
                    [('key', ASCENDING), {'unique': True}],
                    [('category', ASCENDING)]
                ]
            }
        }

        # Create collections and indexes
        collections_created = 0
        indexes_created = 0

        for collection_name, config in collections_config.items():
            try:
                # Check if collection exists
                if collection_name not in db.list_collection_names():
                    # Create collection with options if specified
                    collection_options = {}
                    if config.get('capped'):
                        collection_options['capped'] = True
                        collection_options['size'] = config.get('size', 10000000)
                        if 'max' in config:
                            collection_options['max'] = config['max']

                    db.create_collection(collection_name, **collection_options)
                    logger.info(f"✅ Created collection: {collection_name}")
                    collections_created += 1

                # Get collection
                collection = db[collection_name]

                # Create validation schema if specified
                if 'validation' in config:
                    try:
                        db.command('collMod', collection_name, **config['validation'])
                        logger.info(f"✅ Applied validation schema to: {collection_name}")
                    except OperationFailure as e:
                        if 'already has a schema' not in str(e):
                            logger.warning(f"⚠️ Could not apply validation to {collection_name}: {e}")

                # Create indexes
                if 'indexes' in config:
                    for index_spec in config['indexes']:
                        try:
                            # Handle index specification format
                            if isinstance(index_spec, list):
                                keys = index_spec[0]
                                options = index_spec[1] if len(index_spec) > 1 else {}
                            else:
                                keys = index_spec
                                options = {}

                            # Create index
                            collection.create_index(keys, **options)
                            indexes_created += 1

                        except Exception as e:
                            if 'already exists' not in str(e):
                                logger.warning(f"⚠️ Could not create index for {collection_name}: {e}")

                # Create default documents for system_config
                if collection_name == 'system_config':
                    default_configs = [
                        {
                            'key': 'system_status',
                            'value': 'active',
                            'category': 'system',
                            'description': 'Overall system status',
                            'updated_at': datetime.utcnow()
                        },
                        {
                            'key': 'maintenance_mode',
                            'value': False,
                            'category': 'system',
                            'description': 'System maintenance mode',
                            'updated_at': datetime.utcnow()
                        },
                        {
                            'key': 'trading_hours_start',
                            'value': '09:15',
                            'category': 'trading',
                            'description': 'Trading hours start time',
                            'updated_at': datetime.utcnow()
                        },
                        {
                            'key': 'trading_hours_end',
                            'value': '15:30',
                            'category': 'trading',
                            'description': 'Trading hours end time',
                            'updated_at': datetime.utcnow()
                        }
                    ]

                    for config_item in default_configs:
                        try:
                            collection.update_one(
                                {'key': config_item['key']},
                                {'$setOnInsert': config_item},
                                upsert=True
                            )
                        except Exception as e:
                            logger.warning(f"⚠️ Could not insert default config {config_item['key']}: {e}")

            except Exception as e:
                logger.error(f"❌ Error processing collection {collection_name}: {e}")
                continue

        # Create text indexes for search
        try:
            db.users.create_index([('username', 'text'), ('email', 'text')])
            db.clients.create_index([('client_id', 'text'), ('name', 'text')])
            db.instruments.create_index([('symbol', 'text'), ('name', 'text')])
            logger.info("✅ Created text indexes for search")
        except Exception as e:
            logger.warning(f"⚠️ Could not create text indexes: {e}")

        # Verify database initialization
        try:
            # Test write and read
            test_doc = {
                '_id': 'system_init_test',
                'initialized_at': datetime.utcnow(),
                'version': '1.0.0',
                'status': 'success'
            }

            test_collection = db['system_init_log']
            test_collection.insert_one(test_doc)
            test_result = test_collection.find_one({'_id': 'system_init_test'})

            if test_result:
                logger.info(f"✅ Database initialization verified")
                test_collection.delete_one({'_id': 'system_init_test'})
            else:
                logger.warning("⚠️ Database initialization test failed")

        except Exception as e:
            logger.error(f"❌ Database verification failed: {e}")

        # Log summary
        total_collections = len(db.list_collection_names())
        logger.info(f"""
        📊 MongoDB Initialization Summary:
        =================================
        ✅ Connected to: {db.name}
        ✅ Collections created: {collections_created}
        ✅ Total collections: {total_collections}
        ✅ Indexes created: {indexes_created}
        ✅ Status: INITIALIZED
        =================================
        """)

        return db

    except Exception as e:
        logger.error(f"❌ Database initialization failed: {e}", exc_info=True)
        return None

def get_collection(collection_name: str):
    """
    Safe collection getter with connection check
    """
    try:
        db = get_db()
        if db is None:
            raise ConnectionError("Database connection not available")

        if collection_name not in db.list_collection_names():
            logger.warning(f"Collection '{collection_name}' does not exist, creating...")
            init_db()  # Re-initialize if collection missing

        return db[collection_name]

    except Exception as e:
        logger.error(f"❌ Error getting collection {collection_name}: {e}")
        raise

def check_connection() -> Dict:
    """
    Check MongoDB connection and return status
    """
    try:
        db = get_db()
        if db is None:
            return {
                'status': 'error',
                'message': 'Cannot connect to MongoDB',
                'timestamp': datetime.utcnow()
            }

        # Run diagnostics
        server_status = db.command('serverStatus')
        db_stats = db.command('dbStats')

        return {
            'status': 'connected',
            'database': db.name,
            'host': f"{db.client.address[0]}:{db.client.address[1]}",
            'collections': len(db.list_collection_names()),
            'server_version': server_status.get('version', 'Unknown'),
            'storage_size': db_stats.get('storageSize', 0),
            'data_size': db_stats.get('dataSize', 0),
            'index_size': db_stats.get('indexSize', 0),
            'uptime': server_status.get('uptime', 0),
            'connections': server_status.get('connections', {}).get('current', 0),
            'timestamp': datetime.utcnow()
        }

    except Exception as e:
        return {
            'status': 'error',
            'message': str(e),
            'timestamp': datetime.utcnow()
        }

def cleanup_old_data(days: int = 90):
    """
    Cleanup old data from logs and audit trail
    """
    try:
        db = get_db()
        if db is None:
            return

        cutoff_date = datetime.utcnow() - timedelta(days=days)

        # Clean old logs
        logs_deleted = db.logs.delete_many({
            'timestamp': {'$lt': cutoff_date},
            'level': {'$in': ['DEBUG', 'INFO']}  # Keep ERROR and WARNING longer
        }).deleted_count

        # Clean old audit trail
        audit_deleted = db.audit_trail.delete_many({
            'timestamp': {'$lt': cutoff_date},
            'action': {'$nin': ['DELETE', 'SUSPEND', 'CRITICAL']}  # Keep critical actions
        }).deleted_count

        if logs_deleted > 0 or audit_deleted > 0:
            logger.info(f"🧹 Cleaned up {logs_deleted} logs and {audit_deleted} audit records older than {days} days")

    except Exception as e:
        logger.error(f"❌ Error cleaning up old data: {e}")

# Initialize on import
if __name__ == "__main__":
    # Test connection and initialization
    print("🧪 Testing MongoDB connection...")
    status = check_connection()
    print(f"Connection Status: {status['status']}")

    if status['status'] == 'connected':
        print("✅ MongoDB connection successful")
        db = init_db()
        if db:
            print("✅ Database initialization completed")
    else:
        print(f"❌ MongoDB connection failed: {status['message']}")