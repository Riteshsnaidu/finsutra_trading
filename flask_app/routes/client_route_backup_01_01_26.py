# flask_app/routes/client_routes.py
# COMPLETE FIXED VERSION WITH MONGODB CONNECTION

from flask_app.auth.decorators import client_login_required
from flask import Blueprint, render_template, session, jsonify, request, redirect, flash, url_for
from flask_app.extensions import mongo
from functools import wraps
from datetime import datetime
import random
import os
import sys
import logging

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

client_bp = Blueprint('client', __name__, url_prefix='/client')

# ===========================================================================
# ENGINE IMPORT - FIXED WITH MONGODB CONNECTION
# ===========================================================================

# Add trading engine to path
engine_path = '/home/runner/workspace/finsutra_trading/trading_engine'
if engine_path not in sys.path:
    sys.path.insert(0, engine_path)
    logger.info(f"✅ Added engine path: {engine_path}")

# Import PyMongo for direct connection
try:
    from pymongo import MongoClient
    logger.info("✅ PyMongo imported successfully")
except ImportError as e:
    logger.error(f"❌ PyMongo import failed: {e}")
    MongoClient = None

# Global MongoDB client for engine
_engine_mongo_client = None

def get_engine_mongo_client():
    """Get MongoDB client for engine (outside Flask context)"""
    global _engine_mongo_client

    if _engine_mongo_client is None and MongoClient:
        try:
            # Get MongoDB URI from environment or use default
            mongo_uri = os.environ.get('MONGO_URI', 'mongodb://localhost:27017/finsutra_trading')

            # Clean up URI
            if '//localhost' in mongo_uri and not mongo_uri.endswith('/'):
                mongo_uri = mongo_uri + '/'

            logger.info(f"🔗 Creating engine MongoDB connection: {mongo_uri[:50]}...")

            _engine_mongo_client = MongoClient(
                mongo_uri,
                serverSelectionTimeoutMS=10000,  # Increased timeout
                connectTimeoutMS=15000,
                socketTimeoutMS=30000,
                maxPoolSize=10,
                retryWrites=True,
                w='majority'
            )

            # Test connection
            _engine_mongo_client.admin.command('ping')
            logger.info("✅ Engine MongoDB connection successful!")

        except Exception as e:
            logger.error(f"❌ Engine MongoDB connection failed: {e}")
            _engine_mongo_client = None

    return _engine_mongo_client

def get_engine_mongo_db():
    """Get MongoDB database for engine"""
    client = get_engine_mongo_client()
    if client:
        try:
            # Extract database name from URI or use default
            mongo_uri = os.environ.get('MONGO_URI', 'mongodb://localhost:27017/finsutra_trading')

            # Parse database name from URI
            db_name = 'finsutra_trading'  # Default

            if 'mongodb://' in mongo_uri:
                # Format: mongodb://host:port/dbname
                parts = mongo_uri.split('/')
                if len(parts) > 3:
                    db_name = parts[-1].split('?')[0] if '?' in parts[-1] else parts[-1]
            elif 'mongodb+srv://' in mongo_uri:
                # Format: mongodb+srv://username:password@cluster/dbname
                parts = mongo_uri.split('/')
                if len(parts) > 3:
                    db_name = parts[-1].split('?')[0] if '?' in parts[-1] else parts[-1]

            if not db_name or db_name == '':
                db_name = 'finsutra_trading'

            logger.info(f"📁 Using database: {db_name}")
            return client[db_name]

        except Exception as e:
            logger.error(f"❌ Error getting database: {e}")
            return None
    return None

# Now try to import engine manager
try:
    from trading_engine.engine_manager import get_or_create_engine

    logger.info("✅ Engine manager imported successfully")

    def get_client_engine(client_id=None):
        """Get or create engine for client with MongoDB connection"""
        try:
            # Get MongoDB database for engine
            engine_db = get_engine_mongo_db()

            if engine_db is not None:
                logger.info(f"🚀 Creating engine for client {client_id} with MongoDB")
                # Get engine with database connection
                engine = get_or_create_engine(client_id, db=engine_db)

                # Verify engine has MongoDB connection
                if hasattr(engine, 'db_connected'):
                    if engine.db_connected:
                        logger.info(f"✅ Engine for {client_id} has MongoDB connection")
                    else:
                        logger.warning(f"⚠️ Engine for {client_id} created but MongoDB not connected")
                else:
                    logger.warning(f"⚠️ Engine for {client_id} doesn't have db_connected attribute")

                return engine
            else:
                logger.warning(f"⚠️ Could not get MongoDB for engine, creating without DB for {client_id}")
                return get_or_create_engine(client_id, db=None)

        except Exception as e:
            logger.error(f"❌ Error getting client engine: {e}")
            # Fallback to engine without DB
            try:
                return get_or_create_engine(client_id, db=None)
            except:
                return None

    ENGINE_AVAILABLE = True

except ImportError as e:
    logger.error(f"❌ Could not import EngineManager: {e}")

    # Mock functions if import fails
    def get_client_engine(client_id=None):
        logger.warning(f"⚠️ EngineManager not available, returning mock for {client_id}")
        return None

    ENGINE_AVAILABLE = False

# ===========================================================================
# HELPER FUNCTIONS
# ===========================================================================

# Login decorator
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user' not in session:
            return redirect('/auth/login')
        return f(*args, **kwargs)
    return decorated_function

# MongoDB connection check - FIXED VERSION
def check_mongodb_connection():
    """Check MongoDB connection status - FIXED"""
    try:
        # ✅ FIX: Proper MongoDB check
        if hasattr(mongo, 'db') and mongo.db is not None:
            mongo.db.command('ping')
            return {'flask_mongo': 'connected', 'engine_mongo': 'checking'}
        return {'flask_mongo': 'not_connected', 'engine_mongo': 'checking'}
    except Exception as e:
        logger.error(f"MongoDB check failed: {e}")
        return {'flask_mongo': 'error', 'engine_mongo': 'checking'}

# ===========================================================================
# 1. AUTHENTICATION & ACCOUNT ROUTES
# ===========================================================================

@client_bp.route('/login', methods=['GET'])
def client_login():
    """Client login page"""
    return render_template('client/client_login.html')

@client_bp.route('/signup', methods=['GET'])
def client_signup():
    """Client signup page"""
    return render_template('client/client_signup.html')

# Ye existing hai - /client/forgot-password ke liye
@client_bp.route('/forgot-password', methods=['GET'])
def client_forgot_password():
    """Forgot password page in client routes"""
    try:
        return render_template('client/forgot_password.html')
    except:
        # Simple fallback
        return '''
        <!DOCTYPE html>
        <html>
        <head><title>Forgot Password</title></head>
        <body>
            <h2>Forgot Password</h2>
            <form method="POST" action="/auth/reset-request">
                <input type="email" name="email" placeholder="Email" required>
                <button type="submit">Reset Password</button>
            </form>
        </body>
        </html>
        '''
# client_routes.py में से ये हटाएं (अगर है तो):
@client_bp.route('/forgot-password', methods=['GET'], endpoint='forgot_password_direct')
def forgot_password_direct():
    """Handle /forgot-password directly"""
    return render_template('client/forgot_password.html')

@client_bp.route('/reset-password', methods=['GET'])
def reset_password():
    """Reset password page"""
    token = request.args.get('token', '')
    return render_template('client/reset_password.html', token=token)

@client_bp.route('/logout')
def client_logout():
    """Logout client"""
    session.clear()
    flash('You have been logged out successfully', 'info')
    return redirect('/client/login')

# ===========================================================================
# 2. MAIN CLIENT PAGES
# ===========================================================================

@client_bp.route('/dashboard', endpoint='dashboard')
@login_required
def client_dashboard():
    """Client dashboard with MongoDB status - UPDATED"""
    # 1. Get client_id (most important)
    client_id = session.get('client_id')
    if not client_id:
        return redirect('/auth/login')

    # 2. ✅ ALWAYS LOAD LATEST BOT STATUS FROM MONGODB - FIXED
    latest_bot_active = session.get('bot_active', False)
    try:
        # ✅ FIX: Proper MongoDB check
        if hasattr(mongo, 'db') and mongo.db is not None:
            # Pehle clients collection check karo
            client_doc = mongo.db.clients.find_one({'client_id': client_id})
            if client_doc:
                latest_bot_active = client_doc.get('bot_active', False)
                logger.info(f"✅ Dashboard: Loaded bot_active={latest_bot_active} from MongoDB CLIENTS")

            # Agar nahi mila to email se check karo
            elif session.get('user'):
                user_doc = mongo.db.users.find_one({'email': session.get('user')})
                if user_doc:
                    latest_bot_active = user_doc.get('bot_active', False)
                    logger.info(f"✅ Dashboard: Loaded bot_active={latest_bot_active} from MongoDB USERS")

            # Session update karo
            session['bot_active'] = latest_bot_active
    except Exception as e:
        logger.error(f"Dashboard MongoDB check error: {e}")

    # 3. Check MongoDB connection
    mongo_status = check_mongodb_connection()

    # Rest of the code same rahega...
    # ... existing dashboard code ...

    # 4. Initialize defaults
    client_code = session.get('client_code')
    user_name = session.get('name', session.get('user', 'User'))
    trading_units = 1
    virtual_pnl = 0
    mongo_connected = mongo_status['flask_mongo'] == 'connected'

    # 5. TRY to load REAL data from config.json
    try:
        import json
        from pathlib import Path

        # Load config.json
        config_path = Path("clients") / client_id / "config.json"
        if config_path.exists():
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)

                # Get REAL values
                client_code = config.get('client_code', client_code)
                user_name = config.get('name', user_name)
                trading_units = config.get('units', 1)

                # ✅ IMPORTANT: MongoDB value overrides config.json value
                # latest_bot_active already set from MongoDB above

                # Update session with correct values
                session['client_code'] = client_code
                session['name'] = user_name
                session['bot_active'] = latest_bot_active  # ✅ MongoDB value

        # Load state.json for P&L
        state_path = Path("clients") / client_id / "state.json"
        if state_path.exists():
            with open(state_path, 'r', encoding='utf-8') as f:
                state = json.load(f)
                virtual_pnl = state.get('realized_pnl', 0)

        # If client_code still not set, use default
        if not client_code:
            client_code = f"FINS-{client_id[:8].upper()}"
            session['client_code'] = client_code

    except Exception as e:
        logger.error(f"Dashboard data error: {e}")

    # 6. Prepare dashboard data
    dashboard_data = {
        'name': user_name,
        'client_code': client_code,
        'bot_active': latest_bot_active,  # ✅ Use MongoDB value
        'virtual_pnl': f"+{virtual_pnl:,}" if virtual_pnl > 0 else f"{virtual_pnl:,}",
        'real_pnl': "0",
        'virtual_trading_started': latest_bot_active,  # ✅ Use MongoDB value
        'trading_units': trading_units,
        'mongo_connected': mongo_connected,
        'engine_available': ENGINE_AVAILABLE
    }

    logger.info(f"📊 Main Dashboard: {client_code} - Bot: {'✅ ACTIVE' if latest_bot_active else '⏸️ INACTIVE'} (from MongoDB)")

    # 7. Render template
    try:
        return render_template('client/client_dashboard.html', **dashboard_data)
    except Exception as e:
        logger.error(f"Template error: {e}")
        # Emergency fallback
        return f"""
        <!DOCTYPE html>
        <html>
        <head><title>Dashboard</title><style>
            body {{ font-family: Arial; padding: 20px; }}
            .card {{ background: #f8f9fa; padding: 20px; border-radius: 10px; margin: 10px 0; }}
            .success {{ color: green; }}
            .error {{ color: red; }}
        </style></head>
        <body>
            <h1>Welcome, {dashboard_data['name']}!</h1>

            <div class="card">
                <h3>Bot Status: <span class="{'success' if latest_bot_active else 'error'}">
                    {'✅ ACTIVE' if latest_bot_active else '⏸️ INACTIVE'}
                </span></h3>
                <p><small>Loaded from MongoDB</small></p>
            </div>

            <div class="card">
                <h3>Database Status:</h3>
                <p>MongoDB: <span class="{'success' if mongo_connected else 'error'}">
                    {'✅ Connected' if mongo_connected else '❌ Not Connected'}
                </span></p>
                <p>Engine: <span class="{'success' if ENGINE_AVAILABLE else 'error'}">
                    {'✅ Available' if ENGINE_AVAILABLE else '❌ Not Available'}
                </span></p>
            </div>

            <div class="card">
                <h3>Client Code: <strong>{dashboard_data['client_code']}</strong></h3>
                <p>Virtual P&L: ₹{dashboard_data['virtual_pnl']}</p>
                <p>Trading Units: {dashboard_data['trading_units']}</p>
                <p><a href="/client/virtual_dashboard">Start Virtual Trading</a></p>
            </div>
        </body>
        </html>
        """

@client_bp.route('/profile')
@login_required
def client_profile():
    """Client profile page"""
    client_code = session.get('client_code', 'FINS-CM4M')
    user_name = session.get('user', 'User')

    # Mock profile data
    profile_data = {
        'client': {
            'name': user_name,
            'email': f"{user_name.lower()}@example.com",
            'client_code': client_code,
            'created_at': '2025-01-15'
        },
        'client_data': {
            'account_active': True,
            'account_type': 'PREMIUM',
            'trading_mode': 'VIRTUAL',
            'verified': True,
            'phone': '98XXXXXX21',
            'pan_number': 'ABCDE1234F',
            'last_login': datetime.now().strftime('%Y-%m-%d %H:%M'),
            'login_count': random.randint(10, 100),
            'two_factor_enabled': False,
            'broker_name': 'Zerodha',
            'broker_configured': True,
            'api_connected': True,
            'exchange': 'NSE',
            'updated_at': datetime.now().strftime('%Y-%m-%d %H:%M')
        },
        'risk_profile': {
            'risk_level': 'MODERATE',
            'risk_score': random.randint(30, 50)
        } if random.choice([True, False]) else None
    }

    try:
        return render_template('client/client_profile.html', **profile_data)
    except Exception as e:
        return render_template('client/client_profile.html', **profile_data)

@client_bp.route('/settings')
@login_required
def client_settings():
    """Client settings page"""
    client_code = session.get('client_code', 'FINS-CM4M')

    settings_data = {
        'client': {
            'name': session.get('user', 'User'),
            'email': f"{session.get('user', 'user').lower()}@example.com",
            'client_code': client_code
        },
        'client_data': {
            'phone': '98XXXXXX21',
            'pan_number': 'ABCDE1234F',
            'address': 'Mumbai, Maharashtra',
            'city': 'Mumbai',
            'state': 'MH',
            'pincode': '400001',
            'two_factor_enabled': False,
            'login_notifications': True,
            'email_notifications': True,
            'sms_alerts': True,
            'market_updates': True,
            'portfolio_alerts': True,
            'updated_at': datetime.now().strftime('%Y-%m-%d %H:%M')
        }
    }

    try:
        return render_template('client/settings.html', **settings_data)
    except Exception as e:
        return render_template('client/settings.html', **settings_data)

@client_bp.route('/broker-setup')
@login_required
def broker_setup():
    """Broker setup page"""
    return render_template('client/broker_setup.html')

# ===========================================================================
# 3. RISK PROFILE ASSESSMENT
# ===========================================================================

@client_bp.route('/risk-profile')
@login_required
def risk_profile():
    """Risk profile assessment page"""
    client_code = session.get('client_code', 'FINS-CM4M')
    user_name = session.get('user', 'User')

    risk_data = {
        'client_name': user_name,
        'client_code': client_code
    }

    try:
        return render_template('client/risk_profile.html', **risk_data)
    except Exception as e:
        return render_template('client/risk_profile.html', **risk_data)

@client_bp.route('/submit-risk-profile', methods=['POST'])
@login_required
def submit_risk_profile():
    """Submit risk profile assessment"""
    try:
        data = request.get_json()

        if not data:
            return jsonify({
                'success': False,
                'error': 'No data provided'
            }), 400

        # Calculate risk score (sum of all answers)
        total_score = sum(data.values())

        # Determine risk level
        if total_score <= 20:
            risk_level = 'CONSERVATIVE'
            risk_color = 'info'
        elif total_score <= 40:
            risk_level = 'MODERATE'
            risk_color = 'success'
        elif total_score <= 55:
            risk_level = 'AGGRESSIVE'
            risk_color = 'warning'
        else:
            risk_level = 'HIGHLY AGGRESSIVE'
            risk_color = 'danger'

        # Save to session (in real app, save to database)
        session['risk_score'] = total_score
        session['risk_level'] = risk_level

        return jsonify({
            'success': True,
            'risk_score': total_score,
            'risk_level': risk_level,
            'risk_color': risk_color,
            'message': 'Risk profile assessment completed successfully'
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

# ===========================================================================
# 4. VIRTUAL TRADING ROUTES
# ===========================================================================

@client_bp.route('/virtual_dashboard')
@login_required
def client_virtual_dashboard():
    """Virtual trading dashboard - FIXED"""
    client_id = session.get('client_id')
    client_code = session.get('client_code', 'FINS-CM4M')
    user_name = session.get('name', session.get('user', 'User'))

    # ✅ CRITICAL: Get bot status from MongoDB (not just session)
    bot_active = session.get('bot_active', False)

    # ✅ ALWAYS CHECK MONGODB FOR LATEST STATUS
    try:
        if hasattr(mongo, 'db') and mongo.db is not None:
            client_doc = mongo.db.clients.find_one({'client_id': client_id})
            if client_doc:
                bot_active = client_doc.get('bot_active', False)
                session['bot_active'] = bot_active  # Update session
                logger.info(f"✅ Virtual Dashboard: Loaded bot_active={bot_active} from MongoDB")
    except Exception as e:
        logger.error(f"Virtual Dashboard MongoDB error: {e}")

    print(f"📊 Virtual Dashboard: {client_code} - Bot Status: {'✅ ACTIVE' if bot_active else '⏸️ INACTIVE'}")

    # ... rest of the code same ...

    # Get units from URL parameter or session
    units = request.args.get('units', session.get('trading_units', 1), type=int)

    # Session mein save karo
    session['trading_units'] = units

    # ✅ MONGODB UPDATE IF URL PARAMETER HAS UNITS
    mongo_updated = False
    if 'units' in request.args:
        try:
            client_id = session.get('client_id')
            if mongo and mongo.db is not None and client_id:
                result = mongo.db.clients.update_one(
                    {'client_id': client_id},
                    {'$set': {
                        'trading_units': units,
                        'units': units,
                        'updated_at': datetime.utcnow()
                    }}
                )
                if result.modified_count > 0:
                    logger.info(f"✅ Dashboard: MongoDB updated units={units} for {client_id}")
                    mongo_updated = True
        except Exception as e:
            logger.error(f"Dashboard MongoDB update error: {e}")

    # Check MongoDB status
    mongo_status = check_mongodb_connection()

    virtual_data = {
        'client_code': client_code,
        'name': user_name,  # ✅ Added name
        'trading_units': units,
        'bot_active': bot_active,  # ✅ MOST IMPORTANT: Pass bot status to template
        'virtual_pnl': random.randint(-5000, 15000),
        'mongo_connected': mongo_status.get('flask_mongo') == 'connected',
        'engine_available': ENGINE_AVAILABLE,
        'mongodb_units_updated': mongo_updated
    }

    logger.info(f"📤 Virtual Dashboard Data: bot_active={bot_active}, name={user_name}")

    try:
        return render_template('client/virtual_dashboard.html', **virtual_data)
    except Exception as e:
        logger.error(f"Template error: {e}")
        return render_template('client/virtual_dashboard.html', **virtual_data)

@client_bp.route('/virtual-unit-selection')
@client_bp.route('/virtual_unit_selection')
@login_required
def virtual_unit_selection():
    """Virtual unit selection page"""
    client_code = session.get('client_code', 'FINS-CM4M')

    unit_data = {
        'client_code': client_code,
        'current_units': session.get('trading_units', 1)
    }

    try:
        return render_template('client/virtual_unit_selection.html', **unit_data)
    except Exception as e:
        return render_template('client/virtual_unit_selection.html', **unit_data)

@client_bp.route('/save-investment-units', methods=['POST'])
@login_required
def save_investment_units():
    """Save investment units for virtual trading"""
    try:
        data = request.get_json()
        if not data:
            return jsonify({
                "status": "error",
                "message": "No data provided"
            }), 400

        units = data.get('units', 1)
        trading_mode = data.get('trading_mode', 'virtual')

        # Get client info from session
        client_id = session.get('client_id')
        client_code = session.get('client_code')

        # Validate units (1-3)
        if units < 1 or units > 3:
            return jsonify({
                "status": "error",
                "message": "Units must be between 1 and 3"
            }), 400

        # ✅ SAVE TO MONGODB - YEH IMPORTANT HAI
        mongo_updated = False
        try:
            if mongo and mongo.db is not None:
                # MongoDB mein update karo
                update_data = {
                    'trading_units': units,
                    'units': units,
                    'updated_at': datetime.utcnow()
                }

                if trading_mode:
                    update_data['trade_mode'] = trading_mode

                # Pehle client_id se try karo
                result = mongo.db.clients.update_one(
                    {'client_id': client_id},
                    {'$set': update_data}
                )

                # Agar nahi mila to client_code se try karo
                if result.matched_count == 0 and client_code:
                    result = mongo.db.clients.update_one(
                        {'client_code': client_code},
                        {'$set': update_data}
                    )

                if result.modified_count > 0:
                    logger.info(f"✅ MongoDB updated: units={units} for client {client_id}")
                    mongo_updated = True
                else:
                    logger.warning(f"⚠️ MongoDB not updated (no match) for {client_id}")
            else:
                logger.warning("⚠️ MongoDB not available")
        except Exception as e:
            logger.error(f"MongoDB units update error: {e}")

        # Save to session
        session['trading_units'] = units
        session['trading_mode'] = trading_mode
        session['virtual_trading_started'] = True

        logger.info(f"Saving investment units: {data} | MongoDB updated: {mongo_updated}")

        return jsonify({
            "status": "success",
            "message": "Investment units saved successfully",
            "data": data,
            "mongodb_updated": mongo_updated,  # Status add karo
            "redirect": f"/client/virtual_dashboard?welcome=true&units={units}",
            "timestamp": datetime.now().isoformat()
        }), 200

    except Exception as e:
        logger.error(f"Error saving units: {e}")
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500
# ===========================================================================
# 5. API ENDPOINTS FOR VIRTUAL TRADING - FIXED WITH MONGODB
# ===========================================================================

@client_bp.route('/api/<client_code>/auto-start-bot', methods=['POST'])
@client_login_required
def auto_start_bot(client_code):
    """Start AI bot for virtual trading - COMPLETE WORKFLOW"""
    if session.get('client_code') != client_code:
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 403

    try:
        client_id = session.get('client_id')
        email = session.get('user')
        name = session.get('name', 'Client')

        print(f"🚀 START BOT REQUEST: {client_code} | {client_id} | {email}")

        # ✅ 1. MONGODB UPDATE (PRIMARY)
        mongo_updated = False
        try:
            if hasattr(mongo, 'db') and mongo.db is not None:
                # CLIENTS collection update
                result1 = mongo.db.clients.update_one(
                    {'client_id': client_id},
                    {
                        '$set': {
                            'bot_active': True,
                            'bot_status': 'running',
                            'trade_mode': 'virtual',
                            'trading_units': session.get('trading_units', 1),
                            'units': session.get('trading_units', 1),
                            'updated_at': datetime.utcnow(),
                            'last_bot_start': datetime.utcnow()
                        }
                    },
                    upsert=True
                )

                # USERS collection update
                result2 = mongo.db.users.update_one(
                    {'email': email},
                    {
                        '$set': {
                            'bot_active': True,
                            'bot_status': 'running',
                            'updated_at': datetime.utcnow()
                        }
                    }
                )

                mongo_updated = result1.modified_count > 0 or result2.modified_count > 0
                print(f"✅ MongoDB updated: bot_active=True | Modified: {mongo_updated}")
        except Exception as e:
            print(f"❌ MongoDB update error: {e}")

        # ✅ 2. CONFIG.JSON UPDATE (LOCAL FILE)
        config_updated = False
        try:
            import json
            from pathlib import Path

            client_dir = Path("clients") / client_id
            client_dir.mkdir(parents=True, exist_ok=True)

            config_path = client_dir / "config.json"

            if config_path.exists():
                with open(config_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)
            else:
                config = {}

            # IMPORTANT: All required fields
            config.update({
                'client_id': client_id,
                'client_code': client_code,
                'name': name,
                'email': email,
                'bot_active': True,
                'bot_status': 'running',
                'trade_mode': 'virtual',
                'units': session.get('trading_units', 1),
                'paper_trade': True,
                'broker': 'none',
                'broker_connected': False,
                'updated_at': datetime.now().isoformat(),
                'bot_started_at': datetime.now().isoformat()
            })

            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=4, default=str)

            config_updated = True
            print(f"✅ Config.json updated: {config_path}")

        except Exception as e:
            print(f"❌ Config save error: {e}")

        # ✅ 3. TRADING ENGINE NOTIFICATION
        engine_notified = False
        try:
            # Get trading engine for this client
            engine = get_client_engine(client_id)
            if engine:
                if hasattr(engine, 'start_bot'):
                    engine.start_bot(client_id)
                    engine_notified = True
                    print(f"✅ Trading engine notified: {client_id}")
                elif hasattr(engine, 'clients') and client_id in engine.clients:
                    engine.clients[client_id].bot_active = True
                    engine_notified = True
                    print(f"✅ Engine client bot_active set to True")
        except Exception as e:
            print(f"⚠️ Engine notification error: {e}")

        # ✅ 4. SESSION UPDATE
        session['bot_active'] = True
        print(f"✅ Session updated: bot_active=True")

        # ✅ 5. RESPONSE
        return jsonify({
            'status': 'success',
            'message': '🤖 AI Bot started successfully!',
            'bot_status': 'running',
            'client_id': client_id,
            'client_code': client_code,
            'mongodb_updated': mongo_updated,
            'config_updated': config_updated,
            'engine_notified': engine_notified,
            'session_updated': True,
            'trade_mode': 'virtual',
            'units': session.get('trading_units', 1),
            'started_at': datetime.now().isoformat()
        })

    except Exception as e:
        print(f"❌ Auto-start error: {e}")
        import traceback
        traceback.print_exc()

        return jsonify({
            'status': 'error',
            'message': f'Error starting bot: {str(e)}',
            'client_code': client_code
        }), 500

@client_bp.route('/api/<client_code>/auto-bot-status', methods=['GET'])
@client_login_required
def auto_bot_status(client_code):
    """Get AI bot status - REAL ENGINE"""
    if session.get('client_code') != client_code:
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 403

    try:
        engine = get_or_create_engine()
        # Use client_code as client_id
        client_id = client_code

        print(f"🔍 Checking status for: {client_id}")

        # Default response if engine not available
        if not engine:
            return jsonify({
                'status': 'success',
                'bot_status': 'stopped',
                'position_open': False,
                'client_id': client_id,
                'last_check': datetime.now().isoformat()
            })

        # Check if client exists in engine
        if client_id in engine.clients:
            client = engine.clients[client_id]

            # Get position info
            position_info = None
            if client.state.get("position_open"):
                position_info = {
                    "mtm": client.state.get("current_mtm", 0),
                    "entry_price": client.state.get("entry_nifty", 0),
                    "strikes": f"{client.state.get('buy_ce_strike')}CE/{client.state.get('buy_pe_strike')}PE"
                }

            return jsonify({
                'status': 'success',
                'bot_status': 'running' if client.bot_active else 'stopped',
                'position_open': client.state.get("position_open", False),
                'current_mtm': client.state.get("current_mtm", 0),
                'units': client.units,
                'client_id': client_id,
                'position_info': position_info,
                'last_action': client.state.get("last_action", ""),
                'last_check': datetime.now().isoformat()
            })

        # Client not in engine yet
        return jsonify({
            'status': 'success',
            'bot_status': 'stopped',
            'position_open': False,
            'client_id': client_id,
            'last_check': datetime.now().isoformat()
        })

    except Exception as e:
        print(f"❌ Bot status error: {e}")
        return jsonify({
            'status': 'success',
            'bot_status': 'stopped',
            'position_open': False,
            'client_id': client_code,
            'last_check': datetime.now().isoformat()
        })
@client_bp.route('/api/<client_code>/stop-bot', methods=['POST'])
@client_login_required
def stop_bot(client_code):
    """Stop AI bot"""
    if session.get('client_code') != client_code:
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 403

    try:
        client_id = session.get('client_id')

        # ✅ 1. ENGINE SE DIRECT CHECK KAREIN
        engine = get_client_engine(client_id)

        if not engine:
            return jsonify({
                'status': 'error',
                'message': 'Engine not found'
            }), 404

        # Engine ke clients se check karein
        client_engine = None
        if hasattr(engine, 'clients') and client_id in engine.clients:
            client_engine = engine.clients[client_id]

        # Agar engine mein nahi hai to config file se check karein
        if not client_engine:
            # Config file se position status check karein
            try:
                import json
                from pathlib import Path

                config_path = Path("clients") / client_id / "config.json"
                if config_path.exists():
                    with open(config_path, 'r', encoding='utf-8') as f:
                        config = json.load(f)

                    # Position check from config
                    if config.get('position_open', False):
                        # ✅ POSITION HAI - MANUAL EXIT SET KAREIN
                        config['manual_exit'] = True
                        config['updated_at'] = datetime.now().isoformat()

                        with open(config_path, 'w', encoding='utf-8') as f:
                            json.dump(config, f, indent=4)

                        # Engine mein bhi update karein agar available hai
                        if hasattr(engine, 'clients') and client_id in engine.clients:
                            engine.clients[client_id].manual_exit = True

                        return jsonify({
                            'status': 'warning',
                            'message': 'Position open hai, manual exit set kiya gaya',
                            'position_open': True,
                            'manual_exit': True,
                            'bot_active': True  # Bot abhi active rahega exit tak
                        })
            except Exception as e:
                logger.error(f"Config check error: {e}")

        # ✅ 2. ENGINE SE CHECK (agar client_engine available hai)
        elif hasattr(client_engine, 'position_open') and client_engine.position_open:
            # Position hai - manual_exit set karein

            # Pehle config file mein update
            try:
                import json
                from pathlib import Path

                config_path = Path("clients") / client_id / "config.json"
                if config_path.exists():
                    with open(config_path, 'r', encoding='utf-8') as f:
                        config = json.load(f)

                    config['manual_exit'] = True
                    config['updated_at'] = datetime.now().isoformat()

                    with open(config_path, 'w', encoding='utf-8') as f:
                        json.dump(config, f, indent=4)
            except Exception as e:
                logger.error(f"Config update error: {e}")

            # Engine mein update
            client_engine.manual_exit = True

            return jsonify({
                'status': 'warning',
                'message': 'Position open hai, manual exit set kiya gaya',
                'position_open': True,
                'manual_exit': True,
                'bot_active': True  # Bot abhi active rahega
            })

        # ✅ 3. AGAR POSITION NAHI HAI - DIRECT BOT STOP
        try:
            import json
            from pathlib import Path

            config_path = Path("clients") / client_id / "config.json"
            if config_path.exists():
                with open(config_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)

                config['bot_active'] = False
                config['updated_at'] = datetime.now().isoformat()

                with open(config_path, 'w', encoding='utf-8') as f:
                    json.dump(config, f, indent=4)
        except Exception as e:
            logger.error(f"Config update error on stop: {e}")

        # Engine update karein
        if client_engine:
            client_engine.bot_active = False
            client_engine.manual_exit = False  # Reset manual exit
        elif hasattr(engine, 'clients') and client_id in engine.clients:
            engine.clients[client_id].bot_active = False
            engine.clients[client_id].manual_exit = False

        # ✅ UPDATE SESSION
        session['bot_active'] = False

        return jsonify({
            'status': 'success',
            'message': 'Bot stopped successfully (no position)',
            'bot_status': 'stopped',
            'position_open': False,
            'session_updated': True
        })

    except Exception as e:
        logger.error(f"Stop bot error: {e}")
        return jsonify({
            'status': 'error',
            'message': f'Error: {str(e)}'
        }), 500

@client_bp.route('/api/market-conditions', methods=['GET'])
def market_conditions():
    """Get current market conditions - REAL DATA"""
    try:
        client_id = session.get("client_id")
        engine = get_client_engine(client_id) if client_id else None

        if engine and hasattr(engine, 'market_data'):
            # Use real data
            nifty_price = round(engine.market_data.nifty_ltp, 2)
            vix = round(engine.market_data.vix_value, 2)
            market_open = engine.is_market_open()
            logger.info(f"📈 Using real market data: NIFTY={nifty_price}, VIX={vix}")
        else:
            # Fallback to mock data
            nifty_price = 22000 + random.randint(-100, 100)
            vix = random.uniform(10, 20)
            market_open = True  # Assume market is open
            logger.info(f"📈 Using mock market data: NIFTY={nifty_price}, VIX={vix}")

        return jsonify({
            'nifty': nifty_price,
            'vix': vix,
            'market_open': market_open,
            'timestamp': datetime.now().isoformat(),
            'data_source': 'real' if engine and hasattr(engine, 'market_data') else 'mock'
        })

    except Exception as e:
        logger.error(f"Market conditions error: {e}")
        # Return mock data as fallback
        return jsonify({
            'nifty': 26164.25,
            'vix': 9.2,
            'market_open': True,
            'timestamp': datetime.now().isoformat(),
            'data_source': 'fallback'
        })

@client_bp.route('/api/<client_code>/get-position-state', methods=['GET'])
@client_login_required
def get_position_state(client_code):
    """Get current position state from state.json"""
    try:
        import json
        from pathlib import Path

        client_id = session.get('client_id')

        # Path to state.json
        state_path = Path("clients") / client_id / "state.json"

        if not state_path.exists():
            return jsonify({
                "position_open": False,
                "message": "No position data found"
            })

        with open(state_path, 'r', encoding='utf-8') as f:
            state_data = json.load(f)

        return jsonify(state_data)

    except Exception as e:
        print(f"Error reading state.json: {e}")
        return jsonify({
            "position_open": False,
            "error": str(e)
        }), 500
@client_bp.route('/api/<client_code>/get-config', methods=['GET'])
@client_login_required
def get_client_config(client_code):
    """Get client configuration from config.json"""
    try:
        import json
        from pathlib import Path

        client_id = session.get('client_id')

        # Path to config.json
        config_path = Path("clients") / client_id / "config.json"

        if not config_path.exists():
            return jsonify({
                "units": 1,
                "bot_active": False,
                "message": "Config file not found, using defaults"
            })

        with open(config_path, 'r', encoding='utf-8') as f:
            config_data = json.load(f)

        return jsonify(config_data)

    except Exception as e:
        print(f"Error reading config.json: {e}")
        return jsonify({
            "units": 1,
            "bot_active": False,
            "error": str(e)
        }), 500


# ===========================================================================
# 6. SETTINGS & PROFILE API
# ===========================================================================

@client_bp.route('/api/update-profile', methods=['POST'])
@login_required
def update_profile():
    """Update user profile"""
    try:
        data = request.json

        # Update session data (in real app, update database)
        if 'name' in data:
            session['user'] = data['name']

        return jsonify({
            'success': True,
            'message': 'Profile updated successfully'
        })
    except Exception as e:
        logger.error(f"Update profile error: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

# ===========================================================================
# 7. TEST & HEALTH CHECK ENDPOINTS
# ===========================================================================


@client_bp.route('/api/test', methods=['GET'])
def api_test():
    """Test API endpoint with MongoDB status"""
    # Check MongoDB connections
    flask_mongo = 'unknown'
    engine_mongo = 'unknown'

    try:
        if mongo and mongo.db:
            mongo.db.command('ping')
            flask_mongo = 'connected'
    except:
        flask_mongo = 'not_connected'

    try:
        engine_db = get_engine_mongo_db()
        engine_mongo = 'connected' if engine_db else 'not_connected'
    except:
        engine_mongo = 'error'

    return jsonify({
        "status": "ok",
        "message": "Client API is working",
        "endpoint": "/client/api/test",
        "mongodb_status": {
            "flask_mongo": flask_mongo,
            "engine_mongo": engine_mongo
        },
        "engine_available": ENGINE_AVAILABLE,
        "timestamp": datetime.now().isoformat()
    })

@client_bp.route('/health')
def health_check():
    """Health check endpoint with MongoDB"""
    # Check MongoDB
    mongo_status = check_mongodb_connection()

    return jsonify({
        "status": "healthy",
        "service": "client_routes",
        "mongodb": mongo_status,
        "engine_available": ENGINE_AVAILABLE,
        "timestamp": datetime.now().isoformat()
    })

# ===========================================================================
# 8. DEBUG ENDPOINTS
# ===========================================================================

@client_bp.route('/debug-session')
def debug_session():
    """Debug session information"""
    return jsonify({
        "session": dict(session),
        "client_id": session.get('client_id'),
        "client_code": session.get('client_code'),
        "user": session.get('user'),
        "method": request.method
    })

@client_bp.route('/debug-mongodb')
def debug_mongodb():
    """Debug MongoDB connections"""
    result = {
        "flask_mongo": {
            "available": mongo is not None,
            "db": mongo.db.name if mongo and mongo.db else None
        },
        "engine_mongo": {
            "client_available": get_engine_mongo_client() is not None,
            "db_available": get_engine_mongo_db() is not None
        },
        "environment": {
            "MONGO_URI": os.environ.get('MONGO_URI', 'not_set'),
            "ENGINE_AVAILABLE": ENGINE_AVAILABLE
        }
    }

    # Try to get some stats
    try:
        if mongo and mongo.db:
            result["flask_mongo"]["collections"] = mongo.db.list_collection_names()
            result["flask_mongo"]["users_count"] = mongo.db.users.count_documents({})
    except Exception as e:
        result["flask_mongo"]["error"] = str(e)

    try:
        engine_db = get_engine_mongo_db()
        if engine_db is not None:
            result["engine_mongo"]["collections"] = engine_db.list_collection_names()
    except Exception as e:
        result["engine_mongo"]["error"] = str(e)

    return jsonify(result)

# ===========================================================================
# YAHAN PAR ADD KARO (debug-mongodb ke baad)
# ===========================================================================

@client_bp.route('/debug-mongo-bot-status')
@login_required
def debug_mongo_bot_status():
    """Debug MongoDB bot status"""
    client_id = session.get('client_id')
    email = session.get('user')

    result = {
        'session_bot_active': session.get('bot_active'),
        'client_id': client_id,
        'email': email
    }

    try:
        # ✅ FIX: Proper MongoDB check
        if hasattr(mongo, 'db') and mongo.db is not None:
            # Check clients collection
            client_doc = mongo.db.clients.find_one({'client_id': client_id})
            if client_doc:
                result['mongo_clients_bot_active'] = client_doc.get('bot_active')
                result['mongo_clients_found'] = True
                result['mongo_clients_doc'] = {
                    'name': client_doc.get('name'),
                    'client_code': client_doc.get('client_code'),
                    'updated_at': str(client_doc.get('updated_at'))
                }
            else:
                result['mongo_clients_found'] = False

            # Check users collection
            user_doc = mongo.db.users.find_one({'email': email})
            if user_doc:
                result['mongo_users_bot_active'] = user_doc.get('bot_active')
                result['mongo_users_found'] = True
                result['mongo_users_doc'] = {
                    'name': user_doc.get('name'),
                    'role': user_doc.get('role'),
                    'last_login': str(user_doc.get('last_login'))
                }
            else:
                result['mongo_users_found'] = False

            # Counts for debugging
            result['counts'] = {
                'total_clients': mongo.db.clients.count_documents({}),
                'total_users': mongo.db.users.count_documents({}),
                'active_bots_clients': mongo.db.clients.count_documents({'bot_active': True}),
                'active_bots_users': mongo.db.users.count_documents({'bot_active': True})
            }
    except Exception as e:
        result['error'] = str(e)

    return jsonify(result)

@client_bp.route('/test-save', methods=['POST'])
def test_save():
    """Test endpoint for saving units"""
    try:
        data = request.get_json() or {}
        return jsonify({
            "status": "success",
            "message": "Test endpoint working",
            "received": data,
            "session_user": session.get('user'),
            "mongodb_connected": mongo.db is not None if mongo else False
        })
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500




# ===========================================================================
# 9. REDIRECTS & FALLBACKS
# ===========================================================================

@client_bp.route('/')
def client_index():
    """Redirect /client/ to /client/dashboard or login"""
    if 'user' in session:
        return redirect('/client/dashboard')
    return redirect('/client/login')

# ===========================================================================
# INITIALIZATION LOG
# ===========================================================================

logger.info("=" * 80)
logger.info("✅ CLIENT ROUTES INITIALIZED")
logger.info(f"📊 MongoDB Engine Client: {'Available' if get_engine_mongo_client() else 'Not Available'}")
logger.info(f"🚀 Engine Manager: {'Available' if ENGINE_AVAILABLE else 'Not Available'}")
logger.info("=" * 80)