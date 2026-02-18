"""
FINSUTRA Authentication Routes
Handles client signup, login, and automatic client setup
FIXED VERSION WITH CORRECT PATHS AND MONGODB
"""

from flask import Blueprint, render_template, request, session, redirect, url_for, flash, jsonify
from functools import wraps
import os
import re
import secrets
import json
from pathlib import Path
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')

from pathlib import Path
import os

# Root level clients folder (active wala - workspace root)
PROJECT_ROOT = Path.cwd()  # /home/runner/workspace
print(f"📁 Active Project Root (CWD): {PROJECT_ROOT}")
print(f"📁 Exists: {PROJECT_ROOT.exists()}")

# ====================== MONGODB FUNCTIONS ======================

def save_to_mongodb(client_data, collection_name="users"):
    """
    Save data to MongoDB with error handling
    """
    try:
        from flask_app.extensions import mongo

        if not mongo or mongo.db is None:
            print("⚠️ MongoDB not available in extensions")
            return False

        if collection_name == "users":
            # Check if user already exists
            existing = mongo.db.users.find_one({"email": client_data.get("email")})
            if existing:
                print(f"⚠️ User already exists in MongoDB: {client_data.get('email')}")
                return True

            # Insert new user
            result = mongo.db.users.insert_one(client_data)
            print(f"✅ MongoDB USERS: Saved {client_data.get('email')} with ID: {result.inserted_id}")
            return True

        elif collection_name == "clients":
            # Insert client record
            result = mongo.db.clients.insert_one(client_data)
            print(f"✅ MongoDB CLIENTS: Saved {client_data.get('client_code')} with ID: {result.inserted_id}")
            return True


    except Exception as e:
        print(f"❌ MongoDB save error: {e}")
        return False


from datetime import datetime
from werkzeug.security import generate_password_hash


def save_user_to_mongodb(
    name, email, phone, client_code, client_id, password=None,
    pan_number="", aadhaar_number="", address="", bank_account=""
):
    """
    Save user to MongoDB users collection
    """
    try:
        user_doc = {
            "name": name,
            "email": email,
            "phone": phone,
            "client_code": client_code,
            "client_id": client_id,
            "role": "client",
            "status": "active",
            "created_at": datetime.now(),
            "last_login": datetime.now(),
            "investment_amount": 0,
            "current_balance": 0,
            "total_profit": 0,
            "trading_units": 1,
            "bot_active": False,
            "pan_number": pan_number,
            "aadhaar_number": aadhaar_number,
            "address": address,
            "bank_account": bank_account,
            "source": "signup_process"
        }

        if password:
            user_doc["password_hash"] = generate_password_hash(password)

        return save_to_mongodb(user_doc, "users")

    except Exception as e:
        print(f"❌ Error creating user doc: {e}")
        return False


def save_client_to_mongodb(client_id, client_code, name, email, phone):
    """
    Save client to MongoDB clients collection
    """
    try:
        client_doc = {
            "client_id": client_id,
            "client_code": client_code,
            "name": name,
            "email": email,
            "phone": phone,
            "trading_units": 1,
            "bot_active": False,
            "created_at": datetime.now(),
            "updated_at": datetime.now(),
            "status": "active"
        }

        return save_to_mongodb(client_doc, "clients")

    except Exception as e:
        print(f"❌ Error creating client doc: {e}")
        return False

def save_state_to_mongodb(client_id, client_code, state_data=None):
    """
    Save NEW client state to MongoDB in EXACT desired format
    """
    from flask_app.extensions import mongo
    from datetime import datetime
    import json

    try:
        # Agar state_data pass nahi hua, to default state create karo
        if state_data is None:
            state_data = {
                "client_id": client_id,
                "client_code": client_code,
                "position_open": False,
                "manual_exit": False,  # ✅ YEH NAYA FIELD ADD KARO
                "entry_time": None,
                "entry_nifty": 0.0,
                "current_mtm": 0.0,
                "realized_pnl": 0.0,
                "total_trades": 0,
                "winning_trades": 0,
                "current_expiry": None,
                "entry_combined_premium": 0.0,
                "last_action": "Account created",
                "last_action_time": datetime.now().isoformat(),
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat()
            }

        # Safe JSON
        state_data = json.loads(json.dumps(state_data, default=str))

        mongo.db.states.update_one(
            {"client_id": client_id},
            {"$set": {"state_data": state_data, "updated_at": datetime.now()},
             "$setOnInsert": {"created_at": datetime.now()}},
            upsert=True
        )

        print(f"✅ MongoDB STATE saved for {client_id}")
        return True

    except Exception as e:
        print(f"❌ MongoDB STATE save error: {e}")
        return False


# ====================== UTILITY FUNCTIONS ======================

def generate_client_code(email: str, name: str) -> str:
    """
    Generate unique client code like FINS-NAME1234
    """
    # Extract prefix from name or email
    if name and len(name.strip()) >= 4:
        clean_name = ''.join([c for c in name if c.isalpha()])
        prefix = clean_name[:4].upper() if len(clean_name) >= 4 else "USER"
    else:
        email_prefix = email.split('@')[0]
        clean_prefix = ''.join([c for c in email_prefix if c.isalpha()])
        prefix = clean_prefix[:4].upper() if len(clean_prefix) >= 4 else "USER"

    # Generate 4-digit random number (1000-9999)
    random_num = secrets.randbelow(9000) + 1000

    # Final unique code
    client_code = f"FINS-{prefix}{random_num}"

    return client_code

def create_safe_client_id(email: str) -> str:
    """
    Create safe directory name from email
    """
    client_id = email.lower().strip()
    client_id = client_id.replace('@', '_at_')
    client_id = client_id.replace('.', '_')
    client_id = re.sub(r'[^a-z0-9_]', '', client_id)

    if not client_id:
        client_id = f"client_{int(datetime.now().timestamp())}"

    return client_id

def check_email_exists(email: str) -> bool:
    """
    Check if email is already registered in filesystem OR MongoDB
    """
    # Check filesystem
    client_id = create_safe_client_id(email)
    client_dir = PROJECT_ROOT / "clients" / client_id

    # Check MongoDB
    try:
        from flask_app.extensions import mongo
        if mongo and mongo.db is not None:
            existing = mongo.db.users.find_one({"email": email})
            if existing:
                print(f"✅ Email exists in MongoDB: {email}")
                return True
    except:
        pass

    # Check filesystem
    if client_dir.exists():
        print(f"✅ Email exists in filesystem: {email}")
        return True

    return False

def setup_new_client(client_id: str, name: str, email: str, client_code: str, 
                    phone: str = "", pan_number: str = "", 
                    aadhaar_number: str = "", address: str = "", 
                    bank_account: str = "", password: str = "") -> bool:
    """
    Automatically create client files with all details AND save to MongoDB
    FIXED VERSION WITH ABSOLUTE PATHS
    """
    try:
        print(f"\n🎯 Setting up new client: {name} ({email})")
        print(f"📁 Project root: {PROJECT_ROOT}")

        # 1. Create clients directory
        clients_dir = PROJECT_ROOT / "clients"
        clients_dir.mkdir(exist_ok=True)

        client_dir = clients_dir / client_id
        client_dir.mkdir(exist_ok=True)

        print(f"✅ Created client directory: {client_dir}")

        # 2. Create CONFIG.JSON
        config_data = {
            "client_id": client_id,
            "client_code": client_code,
            "name": name,
            "email": email,
            "client_details": {
                "phone": phone,
                "pan_number": pan_number,
                "aadhaar_number": aadhaar_number,
                "address": address,
                "bank_account": bank_account,
                "signup_date": datetime.now().isoformat()
            },
            "units": 1,
            "bot_active": False,
            "paper_trade": True,
            "trade_mode": "virtual",
            "broker": "none",
            "broker_connected": False,
            "broker_credentials": {},
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat()
        }

        config_file = client_dir / "config.json"
        with open(config_file, 'w', encoding='utf-8') as f:
            json.dump(config_data, f, indent=4, default=str)

        print(f"✅ Created config.json: {config_file}")

        # 3. Create STATE.JSON - UPDATED FORMAT
        state_data = {
            "client_id": client_id,
            "client_code": client_code,
            "position_open": False,
            "entry_combined_premium": 0.0,
            "realized_mtm": 0.0,
            "current_mtm": 0.0,
            "entry_time": None,
            "last_price": 0.0,
            "current_expiry": None,
            "buy_ce_strike": 0,
            "buy_pe_strike": 0,
            "short_ce_strike": 0,
            "short_pe_strike": 0,
            "buy_ce_premium": 0.0,
            "buy_pe_premium": 0.0,
            "sell_ce_premium": 0.0,
            "sell_pe_premium": 0.0,
            "entry_lock_until": None,
            "manual_exit": False,
            "stale_count": 0,
            "last_good_fut": 0.0,
            "last_good_time": 0.0,
            "last_mtm_update": datetime.now().isoformat(),
            "current_nifty_ltp": 0.0,
            "realized_pnl": 0.0,
            "total_trades": 0,
            "winning_trades": 0,
            "last_action": "Account created",
            "last_action_time": datetime.now().isoformat(),
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat()
        }

        state_file = client_dir / "state.json"
        with open(state_file, 'w', encoding='utf-8') as f:
            json.dump(state_data, f, indent=4, default=str)

        print(f"✅ Created state.json: {state_file}")
        # 4. Create trades directory
        trades_dir = PROJECT_ROOT / "trades" / client_id
        trades_dir.mkdir(parents=True, exist_ok=True)
        print(f"✅ Created trades directory: {trades_dir}")

        # 5. SAVE TO MONGODB
        print(f"\n📦 Saving to MongoDB...")

        # Save user to MongoDB
        user_saved = save_user_to_mongodb(
            name=name,
            email=email,
            phone=phone,
            client_code=client_code,
            client_id=client_id,
            password=password,
            pan_number=pan_number,
            aadhaar_number=aadhaar_number,
            address=address,
            bank_account=bank_account
        )

        # Save client to MongoDB
        client_saved = save_client_to_mongodb(
            client_id=client_id,
            client_code=client_code,
            name=name,
            email=email,
            phone=phone
        )

        # Save state to MongoDB
        state_saved = save_state_to_mongodb(client_id, client_code)

        print(f"\n📊 SAVE RESULTS:")
        print(f"   👤 MongoDB User: {'✅' if user_saved else '❌'}")
        print(f"   💼 MongoDB Client: {'✅' if client_saved else '❌'}")
        print(f"   📊 MongoDB State: {'✅' if state_saved else '❌'}")
        print(f"   📁 Files: ✅")

        # 6. Send welcome email if configured
        try:
            from finsutra_trading.flask_app.utils.email_manager import email_manager
            email_manager.send_welcome_email(email, name, client_code)
            print(f"   📧 Welcome email: ✅")
        except:
            print(f"   📧 Welcome email: ❌ (service not available)")

        print(f"\n✅ Client setup complete: {name} ({client_code})")
        return True

    except Exception as e:
        print(f"\n❌ Client setup failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def verify_client_exists(client_id: str) -> bool:
    """
    Verify if client directory and files exist
    """
    client_dir = PROJECT_ROOT / "clients" / client_id

    if not client_dir.exists():
        return False

    config_file = client_dir / "config.json"
    state_file = client_dir / "state.json"

    return config_file.exists() and state_file.exists()

def load_client_config(client_id: str):
    """
    Load client configuration
    """
    config_file = PROJECT_ROOT / "clients" / client_id / "config.json"

    if config_file.exists():
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            pass

    return None

def get_bot_status_from_mongodb(email: str):
    """
    Get latest bot status from MongoDB for a user
    """
    try:
        from flask_app.extensions import mongo
        if mongo and mongo.db is not None:
                client = mongo.db.clients.find_one({"email": email})
                if client:
                    return client.get("bot_active", False)

                return bot_active
    except Exception as e:
        print(f"⚠️ Error fetching bot status from MongoDB: {e}")

    return False

# Login required decorator
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'client_id' not in session:
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated_function

# ====================== ROUTES ======================

@auth_bp.route('/login', methods=['GET'])
def login():
    """
    Login page - renders your HTML template
    """
    # Clear any existing session
    session.clear()

    try:
        return render_template('client/client_login.html')
    except Exception as e:
        print(f"Login template error: {e}")
        # Simple fallback login form
        return '''
        <!DOCTYPE html>
        <html>
        <head><title>Login</title><style>body{font-family:Arial;max-width:400px;margin:50px auto;padding:20px;}
        input{width:100%;padding:10px;margin:10px 0;}button{background:#007bff;color:white;padding:10px 20px;border:none;}</style>
        </head><body><h1>Login</h1>
        <form method="POST" action="/auth/login-process">
        <input name="email" type="email" placeholder="Email" required>
        <input name="password" type="password" placeholder="Password" required>
        <button type="submit">Login</button></form>
        <p><a href="/auth/signup">Sign up</a></p></body></html>
        '''

from werkzeug.security import check_password_hash, generate_password_hash

# First, add this helper function BEFORE login_process:
def verify_password(email, password):
    """Verify user password from MongoDB"""
    try:
        from flask_app.extensions import mongo
        if mongo and mongo.db is not None:
            # First check users collection
            user = mongo.db.users.find_one({"email": email})

            if user:
                # Case 1: Has password_hash (new users)
                if user.get("password_hash"):
                    from werkzeug.security import check_password_hash
                    return check_password_hash(user["password_hash"], password)

                # Case 2: Has plain password (old users)
                elif user.get("password"):
                    # Verify plain password AND upgrade to hash
                    if user["password"] == password:
                        # Upgrade to hash
                        from werkzeug.security import generate_password_hash
                        mongo.db.users.update_one(
                            {"_id": user["_id"]},
                            {"$set": {"password_hash": generate_password_hash(password)}}
                        )
                        print(f"✅ Password upgraded to hash for: {email}")
                        return True
                    return False

                # Case 3: No password at all (very old users)
                else:
                    # TEMPORARY FIX: Allow login and set default password
                    print(f"⚠️ User {email} has no password. Setting temporary password.")
                    from werkzeug.security import generate_password_hash
                    default_hash = generate_password_hash("changeme123")
                    mongo.db.users.update_one(
                        {"_id": user["_id"]},
                        {"$set": {"password_hash": default_hash}}
                    )
                    # TEMPORARY: Allow login but log warning
                    print(f"⚠️ Allowing login for {email} with temporary password")
                    return True  # ✅ CHANGE THIS TO True

            # User not found
            return False

    except Exception as e:
        print(f"⚠️ Password verify error: {e}")
        return False

@auth_bp.route('/login-process', methods=['POST'])
def login_process():
    """
    Process login - HTML form se data le raha hai
    """
    email = request.form.get('email', '').strip().lower()
    password = request.form.get('password', '').strip()

    # Basic validation
    if not email or not password:
        flash('❌ Please enter both email and password', 'error')
        return redirect(url_for('auth.login'))

    if len(password) < 6:
        flash('❌ Password must be at least 6 characters', 'error')
        return redirect(url_for('auth.login'))

    print(f"\n🔑 Login attempt: {email}")

    try:
        # 1. Create client ID
        client_id = create_safe_client_id(email)

        # 2. Check if client exists
        client_dir = PROJECT_ROOT / "clients" / client_id

        if not client_dir.exists():
            # New user - create account automatically
            print(f"🆕 New user detected: {email}")

            # Extract name from email
            temp_name = email.split('@')[0].replace('.', ' ').title()

            # Generate client code
            client_code = generate_client_code(email, temp_name)

            # Setup with basic info
            success = setup_new_client(
                client_id=client_id,
                name=temp_name,
                email=email,
                client_code=client_code,
                phone="",
                pan_number="",
                aadhaar_number="",
                address="",
                bank_account="",
                password=password
            )

            if not success:
                flash('❌ Account setup failed. Please try again.', 'error')
                return redirect(url_for('auth.login'))

            flash('✅ New account created automatically!', 'success')
        else:
            # ✅✅✅ EXISTING USER - MUST VERIFY PASSWORD! ✅✅✅
            if not verify_password(email, password):
                flash('❌ गलत ईमेल या पासवर्ड | Invalid email or password', 'error')
                print(f"❌ Failed login attempt: {email}")
                return redirect(url_for('auth.login'))

            print(f"✅ Password verified for: {email}")

            # Files missing check
            if not verify_client_exists(client_id):
                # Files missing - recreate
                temp_name = email.split('@')[0].replace('.', ' ').title()
                client_code = generate_client_code(email, temp_name)
                setup_new_client(client_id, temp_name, email, client_code, password=password)

        # 3. Load client info
        config = load_client_config(client_id)

        if config:
            client_code = config.get('client_code', f"FINS-{client_id[:8].upper()}")
            name = config.get('name', email.split('@')[0].title())
        else:
            client_code = f"FINS-{client_id[:8].upper()}"
            name = email.split('@')[0].title()

        # 4. Get latest bot status from MongoDB - FIXED VERSION
        bot_active = False
        user_data = None  # ✅ Initialize variable

        try:
            from flask_app.extensions import mongo
            # ✅ FIX: Proper MongoDB check
            if hasattr(mongo, 'db') and mongo.db is not None:
                # First check clients collection
                client_data = mongo.db.clients.find_one({"email": email})

                if client_data:
                    bot_active = client_data.get("bot_active", False)
                    print(f"📊 Login: Bot status from MongoDB CLIENTS: {'✅ ACTIVE' if bot_active else '⏸️ INACTIVE'}")
                else:
                    # Check users collection
                    user_data = mongo.db.users.find_one({"email": email})  # ✅ Store in variable
                    if user_data:
                        bot_active = user_data.get("bot_active", False)
                        print(f"📊 Login: Bot status from MongoDB USERS: {'✅ ACTIVE' if bot_active else '⏸️ INACTIVE'}")
                    else:
                        print(f"⚠️ Login: User not found in MongoDB for: {email}")

                        # Create client in MongoDB if not exists
                        client_doc = {
                            "client_id": client_id,
                            "client_code": client_code,
                            "name": name,
                            "email": email,
                            "bot_active": False,
                            "trading_units": 1,
                            "created_at": datetime.now(),
                            "updated_at": datetime.now()
                        }
                        mongo.db.clients.insert_one(client_doc)
                        print(f"✅ Created client in MongoDB: {client_code}")

                # ✅ Fix: Check if user_data exists before using it
                if user_data and not user_data.get("password_hash") and password:
                    mongo.db.users.update_one(
                        {"email": email},
                        {"$set": {"password_hash": generate_password_hash(password)}}
                    )
                    print(f"✅ Password hash saved for: {email}")

        except Exception as e:
            print(f"⚠️ Could not fetch bot status from MongoDB: {e}")
            import traceback
            traceback.print_exc()
            # Fallback to file system
            if config and "bot_active" in config:
                bot_active = config["bot_active"]
                print(f"📊 Login: Bot status from config.json: {'✅ ACTIVE' if bot_active else '⏸️ INACTIVE'}")

        # 5. Set session WITH BOT STATUS
        session['user'] = email
        session['client_id'] = client_id
        session['client_code'] = client_code
        session['name'] = name
        session['bot_active'] = bot_active  # ✅ Store bot status in session

        print(f"✅ Login successful: {name} ({client_code}) - Bot Status: {'✅ ACTIVE' if bot_active else '⏸️ INACTIVE'}")

        # 6. Update last login in MongoDB
        try:
            from flask_app.extensions import mongo
            if hasattr(mongo, 'db') and mongo.db is not None:
                mongo.db.users.update_one(
                    {"email": email},
                    {"$set": {"last_login": datetime.now()}}
                )
                mongo.db.clients.update_one(
                    {"email": email},
                    {"$set": {"last_login": datetime.now()}}
                )
        except Exception as e:
            print(f"⚠️ Last login update error: {e}")

        # 7. Redirect to dashboard
        return redirect(url_for('client.dashboard'))

    except Exception as e:
        print(f"❌ Login error: {e}")
        import traceback
        traceback.print_exc()
        flash(f'❌ Login failed: {str(e)}', 'error')
        return redirect(url_for('auth.login'))


@auth_bp.route('/signup', methods=['GET'])
def signup():
    """
    Signup page - renders your HTML template
    """
    try:
        return render_template('client/client_signup.html')
    except Exception as e:
        print(f"Signup template error: {e}")
        # Simple fallback
        return '''
        <!DOCTYPE html>
        <html><head><title>Sign Up</title><style>body{font-family:Arial;max-width:400px;margin:50px auto;padding:20px;}
        input{width:100%;padding:10px;margin:10px 0;}button{background:#28a745;color:white;padding:10px 20px;border:none;}</style>
        </head><body><h1>Sign Up</h1>
        <form method="POST" action="/auth/signup-process">
        <input name="name" placeholder="Full Name" required>
        <input name="email" type="email" placeholder="Email" required>
        <input name="password" type="password" placeholder="Password" required>
        <button type="submit">Sign Up</button></form>
        <p><a href="/auth/login">Login</a></p></body></html>
        '''

@auth_bp.route('/signup-process', methods=['POST'])
def signup_process():
    """
    Process signup - All HTML form fields handle kar raha hai
    """
    try:
        # Get ALL form fields from HTML
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '').strip()
        confirm_password = request.form.get('confirm_password', '').strip()

        # Additional fields from HTML
        phone = request.form.get('phone', '').strip()
        pan_number = request.form.get('pan_number', '').strip().upper()
        aadhaar_number = request.form.get('aadhaar_number', '').strip()
        address = request.form.get('address', '').strip()
        bank_account = request.form.get('bank_account', '').strip()

        # ========== VALIDATION ==========

        # Required fields
        if not name or not email or not password:
            flash('❌ Please fill all required fields', 'error')
            return redirect(url_for('auth.signup'))

        # Email format
        if '@' not in email or '.' not in email:
            flash('❌ Please enter a valid email address', 'error')
            return redirect(url_for('auth.signup'))

        # Password length
        if len(password) < 6:
            flash('❌ Password must be at least 6 characters', 'error')
            return redirect(url_for('auth.signup'))

        # Password match
        if password != confirm_password:
            flash('❌ Passwords do not match', 'error')
            return redirect(url_for('auth.signup'))

        # Check if email already exists
        if check_email_exists(email):
            flash('❌ An account with this email already exists. Please login.', 'error')
            return redirect(url_for('auth.login'))

        # PAN validation (if provided)
        if pan_number and len(pan_number) != 10:
            flash('❌ PAN number must be 10 characters', 'error')
            return redirect(url_for('auth.signup'))

        # Phone validation (if provided)
        if phone and (len(phone) < 10 or not phone.isdigit()):
            flash('❌ Please enter a valid 10-digit phone number', 'error')
            return redirect(url_for('auth.signup'))

        print(f"\n📝 NEW SIGNUP REQUEST:")
        print(f"   Name: {name}")
        print(f"   Email: {email}")
        print(f"   Phone: {phone}")
        print(f"   PAN: {pan_number}")

        # ========== CLIENT SETUP ==========

        # Generate unique client code
        client_code = generate_client_code(email, name)

        # Create safe client ID
        client_id = create_safe_client_id(email)

        # Setup client with ALL details
        success = setup_new_client(
            client_id=client_id,
            name=name,
            email=email,
            client_code=client_code,
            phone=phone,
            pan_number=pan_number,
            aadhaar_number=aadhaar_number,
            address=address,
            bank_account=bank_account,
            password=password
        )

        if not success:
            flash('❌ Account creation failed. Please try again.', 'error')
            return redirect(url_for('auth.signup'))

        # ========== SESSION SETUP ==========

        session['user'] = email
        session['client_id'] = client_id
        session['client_code'] = client_code
        session['name'] = name
        session['bot_active'] = False  # New user - bot inactive by default

        print(f"🎉 Signup successful: {name} ({client_code}) - Bot Status: ⏸️ INACTIVE (default)")

        # Send admin notification
        try:
            from finsutra_trading.flask_app.utils.email_manager import email_manager
            email_manager.send_admin_alert(
                "NEW CLIENT SIGNUP",
                f"Name: {name}\nEmail: {email}\nClient Code: {client_code}\nPAN: {pan_number}\nPhone: {phone}"
            )
        except:
            print("⚠️ Email alert not sent")

        # Redirect with success message
        flash('✅ Account created successfully! Your Client Code: ' + client_code, 'success')
        return redirect(url_for('client.dashboard', welcome='true'))

    except Exception as e:
        print(f"❌ Signup error: {e}")
        import traceback
        traceback.print_exc()
        flash(f'❌ Signup failed: {str(e)}', 'error')
        return redirect(url_for('auth.signup'))

@auth_bp.route('/logout')
def logout():
    """
    Logout user
    """
    client_code = session.get('client_code', 'UNKNOWN')
    bot_status = session.get('bot_active', False)
    print(f"👋 Logout: {client_code} - Bot was {'ACTIVE' if bot_status else 'INACTIVE'}")

    session.clear()
    return redirect('/')

@auth_bp.route('/check-bot-status')
@login_required
def check_bot_status():
    """
    API to check current bot status (for AJAX calls)
    """
    email = session.get('user')
    if not email:
        return jsonify({"error": "Not logged in"}), 401

    try:
        from flask_app.extensions import mongo
        if mongo and mongo.db is not None:
            client_data = mongo.db.clients.find_one({"email": email})
            if client_data:
                bot_active = client_data.get("bot_active", False)


                # Update session with latest status
                session['bot_active'] = bot_active

                return jsonify({
                    "bot_active": bot_active,
                    "client_code": session.get('client_code'),
                    "updated": True
                })
    except Exception as e:
        print(f"❌ Error checking bot status: {e}")

    return jsonify({
        "bot_active": session.get('bot_active', False),
        "client_code": session.get('client_code'),
        "updated": False
    })

# ====================== API ROUTES ======================

@auth_bp.route('/check-email/<email>')
def check_email_api(email):
    """
    API to check if email exists (for AJAX)
    """
    exists = check_email_exists(email)
    return jsonify({
        'exists': exists,
        'message': 'Email already registered' if exists else 'Email available'
    })

@auth_bp.route('/debug/clients')
def debug_clients():
    """
    Debug endpoint to list all clients (remove in production)
    """
    clients_dir = PROJECT_ROOT / "clients"

    if not clients_dir.exists():
        return "No clients directory found"

    clients = []
    for client_dir in clients_dir.iterdir():
        if client_dir.is_dir():
            config_file = client_dir / "config.json"

            client_info = {
                'id': client_dir.name,
                'config_exists': config_file.exists(),
                'config': {}
            }

            if config_file.exists():
                try:
                    with open(config_file, 'r') as f:
                        config = json.load(f)
                        client_info['config'] = {
                            'name': config.get('name'),
                            'email': config.get('email'),
                            'client_code': config.get('client_code'),
                            'phone': config.get('client_details', {}).get('phone'),
                            'pan': config.get('client_details', {}).get('pan_number'),
                            'bot_active': config.get('bot_active', False)
                        }
                except:
                    pass

            clients.append(client_info)

    html = f"""
    <!DOCTYPE html>
    <html>
    <head><title>Clients Debug</title>
    <style>
        body {{ font-family: Arial; padding: 20px; }}
        table {{ border-collapse: collapse; width: 100%; margin-top: 20px; }}
        th, td {{ border: 1px solid #ddd; padding: 10px; text-align: left; }}
        th {{ background: #f4f4f4; }}
        .success {{ color: green; }}
        .error {{ color: red; }}
        .active {{ background: #d4edda; }}
        .inactive {{ background: #f8d7da; }}
    </style>
    </head>
    <body>
        <h1>Registered Clients ({len(clients)})</h1>
        <table>
            <tr>
                <th>Client ID</th>
                <th>Name</th>
                <th>Email</th>
                <th>Client Code</th>
                <th>Bot Status</th>
                <th>Phone</th>
                <th>PAN</th>
                <th>Config</th>
            </tr>
    """

    for client in clients:
        config = client['config']
        bot_active = config.get('bot_active', False)

        html += f"""
            <tr class="{'active' if bot_active else 'inactive'}">
                <td>{client['id']}</td>
                <td>{config.get('name', 'N/A')}</td>
                <td>{config.get('email', 'N/A')}</td>
                <td><strong>{config.get('client_code', 'N/A')}</strong></td>
                <td><strong>{'✅ ACTIVE' if bot_active else '⏸️ INACTIVE'}</strong></td>
                <td>{config.get('phone', 'N/A')}</td>
                <td>{config.get('pan', 'N/A')}</td>
                <td class="{'success' if client['config_exists'] else 'error'}">
                    {'✅' if client['config_exists'] else '❌'}
                </td>
            </tr>
        """

    html += """
        </table>
        <p><a href="/">← Back to Home</a></p>
    </body>
    </html>
    """

    return html

# ====================== MONGODB TEST ENDPOINT ======================

@auth_bp.route('/test-mongodb')
def test_mongodb():
    """
    Test MongoDB connection
    """
    try:
        from flask_app.extensions import mongo

        if not mongo:
            return jsonify({"status": "error", "message": "MongoDB extension not found"})

        if mongo.db is None:
            return jsonify({"status": "error", "message": "MongoDB database not connected"})

        # Test connection
        mongo.db.command('ping')

        # Get stats
        users_count = mongo.db.users.count_documents({})
        clients_count = mongo.db.clients.count_documents({})
        states_count = mongo.db.states.count_documents({}) if hasattr(mongo.db, 'states') else 0

        # Get active bots count
        active_bots = mongo.db.users.count_documents({"bot_active": True})

        return jsonify({
            "status": "success",
            "message": "MongoDB connected successfully",
            "database": mongo.db.name,
            "stats": {
                "users": users_count,
                "clients": clients_count,
                "states": states_count,
                "active_bots": active_bots
            }
        })

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"MongoDB error: {str(e)}"
        })

@auth_bp.route('/test-paths')
def test_paths():
    """
    Test file paths
    """
    import os

    paths = {
        "project_root": str(PROJECT_ROOT),
        "project_root_exists": PROJECT_ROOT.exists(),
        "clients_dir": str(PROJECT_ROOT / "clients"),
        "clients_dir_exists": (PROJECT_ROOT / "clients").exists(),
        "current_working_dir": os.getcwd(),
        "__file__": __file__
    }

    # List clients if exists
    if (PROJECT_ROOT / "clients").exists():
        paths["clients_list"] = os.listdir(str(PROJECT_ROOT / "clients"))

    return jsonify(paths)

print("=" * 70)
print("✅ AUTH ROUTES LOADED - WITH ABSOLUTE PATHS FIX")
print(f"📁 Project Root: {PROJECT_ROOT}")
print("=" * 70)
# ====================== PASSWORD RESET ROUTES ======================

@auth_bp.route('/forgot-password', methods=['GET'])
def forgot_password():
    """Forgot password page"""
    try:
        return render_template('client/forgot_password.html')
    except:
        # Simple fallback form
        return '''
        <!DOCTYPE html>
        <html>
        <head><title>Forgot Password</title><style>
            body{font-family:Arial;max-width:400px;margin:50px auto;padding:20px;}
            input{width:100%;padding:10px;margin:10px 0;}
            button{background:#007bff;color:white;padding:10px 20px;border:none;width:100%;}
        </style></head>
        <body>
            <h2>Reset Password</h2>
            <form method="POST" action="/auth/reset-request">
                <input type="email" name="email" placeholder="Enter your email" required>
                <button type="submit">Send Reset Link</button>
            </form>
            <p><a href="/auth/login">← Back to Login</a></p>
        </body>
        </html>
        '''

@auth_bp.route('/reset-request', methods=['POST'])
def reset_request():
    try:
        email = request.form.get('email', '').strip().lower()

        if not email:
            flash('Please enter your email address', 'error')
            return redirect(url_for('auth.forgot_password'))

        exists = check_email_exists(email)
        if not exists:
            flash('If your email is registered, you will receive a reset link shortly.', 'info')
            return redirect(url_for('auth.login'))

        # ----------------- FIX -----------------
        # Generate reset token
        import secrets
        from datetime import datetime, timedelta
        from flask import current_app

        token = secrets.token_urlsafe(32)
        expiry = datetime.utcnow() + timedelta(hours=1)

        # Save to MongoDB
        from flask_app.extensions import mongo
        reset_data = {
            'email': email,
            'token': token,
            'expiry': expiry,
            'used': False,
            'created_at': datetime.utcnow()
        }

        if mongo and mongo.db is not None:
            mongo.db.password_resets.delete_many({'email': email})
            mongo.db.password_resets.insert_one(reset_data)
            print(f"✅ Reset token saved for: {email}")

        # ----------------- CRUCIAL FIX -----------------
        # Set APP_URL dynamically so email link works
        current_app.config['APP_URL'] = request.host_url.rstrip('/')

        # Send reset email
        from flask_app.utils.email_sender import send_reset_email
        success = send_reset_email(email, token)

        if success:
            flash('✅ Password reset link sent to your email. Please check your inbox.', 'success')
        else:
            flash('⚠️ Unable to send reset email. Contact support.', 'error')

        return redirect(url_for('auth.forgot_password'))

    except Exception as e:
        print(f"❌ Reset request error: {e}")
        flash('An error occurred. Please try again.', 'error')
        return redirect(url_for('auth.forgot_password'))


@auth_bp.route('/reset-password/<token>', methods=['GET'])
def reset_password_form(token):
    """Show reset password form"""
    try:
        # Validate token
        from flask_app.extensions import mongo
        from datetime import datetime

        if mongo and mongo.db is not None:
            reset_data = mongo.db.password_resets.find_one({
                'token': token,
                'used': False,
                'expiry': {'$gt': datetime.utcnow()}
            })

            if not reset_data:
                flash('Invalid or expired reset link', 'error')
                return redirect(url_for('auth.forgot_password'))

            return render_template('client/reset_password_form.html', token=token)

        flash('Reset service unavailable', 'error')
        return redirect(url_for('auth.forgot_password'))

    except Exception as e:
        print(f"❌ Reset form error: {e}")
        flash('Invalid reset link', 'error')
        return redirect(url_for('auth.forgot_password'))

@auth_bp.route('/reset-password/<token>', methods=['POST'])
def reset_password_submit(token):
    """Handle password reset submission"""
    try:
        password = request.form.get('password', '').strip()
        confirm_password = request.form.get('confirm_password', '').strip()

        # Validate
        if not password or not confirm_password:
            flash('Please enter both passwords', 'error')
            return redirect(f'/auth/reset-password/{token}')

        if password != confirm_password:
            flash('Passwords do not match', 'error')
            return redirect(f'/auth/reset-password/{token}')

        if len(password) < 6:
            flash('Password must be at least 6 characters', 'error')
            return redirect(f'/auth/reset-password/{token}')

        # Verify token
        from flask_app.extensions import mongo
        from datetime import datetime
        from werkzeug.security import generate_password_hash

        if mongo and mongo.db is not None:
            reset_data = mongo.db.password_resets.find_one({
                'token': token,
                'used': False,
                'expiry': {'$gt': datetime.utcnow()}
            })

            if not reset_data:
                flash('Invalid or expired reset link', 'error')
                return redirect(url_for('auth.forgot_password'))

            email = reset_data['email']

            # Update password in users collection
            hashed_password = generate_password_hash(password)

            # Try users collection first
            result = mongo.db.users.update_one(
                {'email': email},
                {'$set': {'password_hash': hashed_password, 'updated_at': datetime.utcnow()}}
            )

            # If not in users, try clients collection
            if result.matched_count == 0:
                mongo.db.clients.update_one(
                    {'email': email},
                    {'$set': {'password_hash': hashed_password, 'updated_at': datetime.utcnow()}}
                )

            # Mark token as used
            mongo.db.password_resets.update_one(
                {'token': token},
                {'$set': {'used': True, 'used_at': datetime.utcnow()}}
            )

            flash('✅ Password reset successful! Now you can login.', 'success')
            return render_template(
                'client/reset_password_form.html',
                token=token,
                success=True
            )


        flash('Reset service unavailable', 'error')
        return redirect(url_for('auth.forgot_password'))

    except Exception as e:
        print(f"❌ Reset password error: {e}")
        flash('An error occurred. Please try again.', 'error')
        return redirect(f'/auth/reset-password/{token}')

