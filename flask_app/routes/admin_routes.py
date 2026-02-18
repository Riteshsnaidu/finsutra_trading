from flask import Blueprint, render_template, request, jsonify, session, redirect, url_for, flash, send_file
from functools import wraps
import os
import json
from datetime import datetime, timedelta
from bson import ObjectId
from bson.json_util import dumps, loads
import bcrypt
import psutil
import hashlib
from io import BytesIO
import csv
import zipfile

# Import MongoDB connection
try:
    from db.mongo import get_db, get_collection
    MONGO_AVAILABLE = True
except ImportError:
    MONGO_AVAILABLE = False
    print("⚠️ MongoDB module not available")

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')

# Admin Authentication Decorator
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'admin' not in session or not session['admin'].get('logged_in'):
            return redirect(url_for('admin.admin_login'))
        return f(*args, **kwargs)
    return decorated_function

# ==================== HELPER FUNCTIONS ====================

def log_audit(action, message, level='info'):
    """Log an audit event to MongoDB"""
    if not MONGO_AVAILABLE:
        return

    try:
        audit_collection = get_collection('audit_logs')

        audit_data = {
            'action': action,
            'message': message,
            'level': level,
            'user_id': session.get('admin', {}).get('user_id', 'system'),
            'user_name': session.get('admin', {}).get('username', 'system'),
            'user_role': session.get('admin', {}).get('role', 'system'),
            'ip_address': request.remote_addr if request else '127.0.0.1',
            'user_agent': request.user_agent.string if request else '',
            'timestamp': datetime.utcnow()
        }

        audit_collection.insert_one(audit_data)

    except Exception as e:
        print(f"Error logging audit: {str(e)}")

def init_admin_user():
    """Create default admin user if not exists"""
    if not MONGO_AVAILABLE:
        return

    try:
        users_collection = get_collection('users')

        # Check if admin exists by username OR email
        admin_exists = users_collection.find_one({
            '$or': [
                {'username': 'admin'},
                {'email': 'admin@finsutra.com'}
            ]
        })

        if not admin_exists:
            # Create default admin
            hashed_password = bcrypt.hashpw('admin123'.encode('utf-8'), bcrypt.gensalt())

            admin_user = {
                'username': 'admin',
                'email': 'admin@finsutra.com',
                'name': 'System Administrator',
                'password_hash': hashed_password.decode('utf-8'),
                'role': 'admin',
                'status': 'active',
                'is_super_admin': True,
                'created_at': datetime.utcnow(),
                'updated_at': datetime.utcnow()
            }

            users_collection.insert_one(admin_user)
            print("✅ Default admin user created")
        else:
            print("✅ Admin user already exists")

    except Exception as e:
        print(f"⚠️ Warning creating admin user: {str(e)}")

# Run initialization
init_admin_user()

# ==================== PAGE ROUTES ====================

# Admin Login Page
@admin_bp.route('/login', methods=['GET'])
def admin_login():
    if 'admin' in session and session['admin'].get('logged_in'):
        return redirect(url_for('admin.dashboard'))
    return render_template('admin/admin_login.html')

# Admin Login API
@admin_bp.route('/login', methods=['POST'])
def admin_login_api():
    try:
        if not request.is_json:
            return jsonify({
                'success': False,
                'message': 'Invalid request format. Expected JSON.'
            }), 400

        data = request.get_json()
        username = data.get('username')
        password = data.get('password')

        # Safety: Ensure password is string
        if password is None:
            password = ''
        if not isinstance(password, str):
            password = str(password)

        print(f"Login attempt: username={username}, password length={len(password)}")

        if not username or not password:
            return jsonify({
                'success': False,
                'message': 'Username and password are required'
            }), 400

        # Hardcoded credentials - always strings
        ADMIN_USERNAME = os.environ.get('ADMIN_USERNAME', 'admin')
        ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD', 'admin123')

        # Direct string comparison - no encoding, no hashing
        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session['admin'] = {
                'logged_in': True,
                'username': username,
                'role': 'admin',
                'login_time': datetime.utcnow().isoformat()
            }
            print(f"✅ Login successful for user: {username}")
            return jsonify({
                'success': True,
                'message': 'Login successful',
                'redirect': url_for('admin.dashboard')
            })
        else:
            print(f"❌ Login failed for user: {username}")
            return jsonify({
                'success': False,
                'message': 'Invalid username or password'
            }), 401

    except Exception as e:
        print(f"Login error: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({
            'success': False,
            'message': 'Server error'
        }), 500

# Main Professional Dashboard
@admin_bp.route('/dashboard')
@admin_required
def dashboard():
    """Main professional admin dashboard"""
    try:
        # Get current admin info
        admin_name = session['admin'].get('username', 'Admin')
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        if not MONGO_AVAILABLE:
            # Demo data
            return render_template('admin/admin_dashboard.html',
                                 admin_name=admin_name,
                                 now=now,
                                 total_clients=5,
                                 active_clients=3,
                                 active_bots=2,
                                 folders_created=3,
                                 clients=[
                                     {
                                         'id': '1',
                                         'name': 'Demo Client 1',
                                         'email': 'demo1@finsutra.com',
                                         'client_code': 'FST001',
                                         'phone': '9876543210',
                                         'pan_number': 'ABCDE1234F',
                                         'expiry': (datetime.now() + timedelta(days=60)).strftime('%Y-%m-%d'),
                                         'active': 1,
                                         'bot_active': 1
                                     },
                                     {
                                         'id': '2',
                                         'name': 'Demo Client 2',
                                         'email': 'demo2@finsutra.com',
                                         'client_code': 'FST002',
                                         'phone': '9876543211',
                                         'pan_number': 'ABCDE1234G',
                                         'expiry': (datetime.now() - timedelta(days=10)).strftime('%Y-%m-%d'),
                                         'active': 0,
                                         'bot_active': 0
                                     }
                                 ],
                                 compliance_stats={
                                     'next_archive': (datetime.now() + timedelta(days=7)).strftime('%Y-%m-%d'),
                                     'retention_status': 'Active'
                                 })

        # MongoDB से real data लोड करें
        users_collection = get_collection('users')

        # Get all clients
        clients_list = list(users_collection.find({}).sort('created_at', -1))

        # Format clients
        clients = []
        for client in clients_list:
            clients.append({
                'id': str(client['_id']),
                'name': client.get('name', 'Unknown'),
                'email': client.get('email', ''),
                'client_code': client.get('client_code', 'N/A'),
                'phone': client.get('phone', ''),
                'pan_number': client.get('pan_number', ''),
                'expiry': client.get('expiry_date', '').strftime('%Y-%m-%d') if client.get('expiry_date') else '',
                'active': 1 if client.get('status') == 'active' else 0,
                'bot_active': 1 if client.get('bot_active') else 0
            })

        # Get stats
        total_clients = len(clients_list)
        active_clients = sum(1 for c in clients_list if c.get('status') == 'active')
        active_bots = sum(1 for c in clients_list if c.get('bot_active'))

        # Check folders (if you have folder tracking)
        import os
        folder_path = '/data/clients'
        folders_created = 0
        if os.path.exists(folder_path):
            folders_created = len([name for name in os.listdir(folder_path) 
                                 if os.path.isdir(os.path.join(folder_path, name))])

        return render_template('admin/admin_dashboard.html',
                             admin_name=admin_name,
                             now=now,
                             total_clients=total_clients,
                             active_clients=active_clients,
                             active_bots=active_bots,
                             folders_created=folders_created,
                             clients=clients,
                             compliance_stats={
                                 'next_archive': (datetime.now() + timedelta(days=7)).strftime('%Y-%m-%d'),
                                 'retention_status': 'Active'
                             })

    except Exception as e:
        print(f"Error loading dashboard: {str(e)}")
        import traceback
        traceback.print_exc()
        # Fallback to simple dashboard
        return redirect(url_for('admin.dashboard_simple'))

# Admin Logout
@admin_bp.route('/logout')
def admin_logout():
    if 'admin' in session:
        log_audit('logout', f'Admin logout: {session["admin"].get("username")}', 'info')
    session.pop('admin', None)
    return redirect(url_for('admin.admin_login'))



# ==================== DEBUG DATA PAGE ====================

@admin_bp.route('/debug-data')
@admin_required
def debug_data():
    """Debug data and database diagnostics page"""
    try:
        admin_name = session['admin'].get('username', 'Admin')
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        # Database information
        db_info = {
            'type': 'Unknown',
            'status': 'Unknown',
            'tables_count': 0,
            'total_rows': 0
        }

        tables_data = []
        clients_structure = []
        recent_clients = []

        if MONGO_AVAILABLE:
            db_info['type'] = 'MongoDB'
            try:
                db = get_db()
                db.command('ping')
                db_info['status'] = 'Connected ✅'

                # Get collections (tables)
                collections = db.list_collection_names()
                db_info['tables_count'] = len(collections)

                # Get collection stats
                for collection_name in collections[:50]:  # Limit to 50 collections
                    try:
                        collection = db[collection_name]
                        count = collection.count_documents({})
                        db_info['total_rows'] += count

                        tables_data.append({
                            'name': collection_name,
                            'rows': count,
                            'size_mb': 0  # MongoDB size would need different calculation
                        })

                        # Get client collection structure
                        if collection_name == 'users':
                            # Get sample document for structure
                            sample = collection.find_one({})
                            if sample:
                                clients_structure = list(sample.keys())

                    except Exception as e:
                        print(f"Error reading collection {collection_name}: {str(e)}")

                # Get recent clients
                users_collection = get_collection('users')
                recent_clients_list = list(users_collection.find({})
                                          .sort('created_at', -1)
                                          .limit(10))

                for client in recent_clients_list:
                    recent_clients.append({
                        'id': str(client.get('_id', '')),
                        'name': client.get('name', 'Unknown'),
                        'email': client.get('email', ''),
                        'client_code': client.get('client_code', ''),
                        'expiry': client.get('expiry_date', '').strftime('%Y-%m-%d') if client.get('expiry_date') else '',
                        'active': '✅' if client.get('status') == 'active' else '❌',
                        'created': client.get('created_at', datetime.utcnow()).strftime('%Y-%m-%d %H:%M:%S')
                    })

            except Exception as e:
                db_info['status'] = f'Error: {str(e)}'

        else:
            # Try SQLite if available
            try:
                import sqlite3
                import os

                # Try to find SQLite database
                db_paths = [
                    'instance/finsutra.db',
                    'finsutra_trading/finsutra.db',
                    'finsutra.db',
                    '/data/finsutra.db'
                ]

                db_path = None
                for path in db_paths:
                    if os.path.exists(path):
                        db_path = path
                        break

                if db_path:
                    db_info['type'] = 'SQLite'
                    conn = sqlite3.connect(db_path)
                    conn.row_factory = sqlite3.Row
                    cursor = conn.cursor()

                    # Get tables
                    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
                    tables = cursor.fetchall()
                    db_info['tables_count'] = len(tables)

                    # Get table info
                    for table in tables:
                        table_name = table[0]

                        # Get row count
                        cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
                        row_count = cursor.fetchone()[0]
                        db_info['total_rows'] += row_count

                        # Get table size (approximate)
                        cursor.execute(f"PRAGMA table_info({table_name})")
                        columns = cursor.fetchall()

                        tables_data.append({
                            'name': table_name,
                            'rows': row_count,
                            'size_mb': 0  # Would need more complex calculation
                        })

                        # Get clients table structure
                        if table_name == 'clients':
                            clients_structure = []
                            for col in columns:
                                clients_structure.append({
                                    'column': col[1],
                                    'type': col[2],
                                    'not_null': bool(col[3]),
                                    'default': col[4]
                                })

                    # Get recent clients
                    try:
                        cursor.execute("""
                            SELECT id, name, email, client_code, expiry, active, created_at 
                            FROM clients 
                            ORDER BY created_at DESC 
                            LIMIT 10
                        """)
                        clients = cursor.fetchall()

                        for client in clients:
                            recent_clients.append({
                                'id': client[0],
                                'name': client[1],
                                'email': client[2],
                                'client_code': client[3],
                                'expiry': client[4],
                                'active': '✅' if client[5] == 1 else '❌',
                                'created': client[6]
                            })
                    except Exception as e:
                        print(f"Error fetching clients: {str(e)}")

                    conn.close()
                    db_info['status'] = 'Connected ✅'
                else:
                    db_info['status'] = 'No database found'

            except Exception as e:
                db_info['status'] = f'Error: {str(e)}'

        return render_template('admin/debug_data.html',
                             admin_name=admin_name,
                             now=now,
                             db_info=db_info,
                             tables_data=tables_data[:50],  # Limit to 50 tables
                             clients_structure=clients_structure,
                             recent_clients=recent_clients)

    except Exception as e:
        print(f"Error in debug data: {str(e)}")
        import traceback
        traceback.print_exc()

        return render_template('admin/debug_data.html',
                             admin_name=session['admin'].get('username', 'Admin'),
                             now=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                             db_info={'status': f'Error: {str(e)}'},
                             tables_data=[],
                             clients_structure=[],
                             recent_clients=[])

# Simple Dashboard
@admin_bp.route('/dashboard-simple')
@admin_required
def dashboard_simple():
    """Simple dashboard view"""
    try:
        if not MONGO_AVAILABLE:
            return render_template('admin/admin_dashboard_simple.html',
                                 admin_name=session['admin'].get('username', 'Admin'),
                                 now=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                                 total_clients=0,
                                 active_clients=0)

        users_collection = get_collection('users')

        total_clients = users_collection.count_documents({})
        active_clients = users_collection.count_documents({'status': 'active'})

        return render_template('admin/admin_dashboard_simple.html',
                             admin_name=session['admin'].get('username', 'Admin'),
                             now=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                             total_clients=total_clients,
                             active_clients=active_clients)

    except Exception as e:
        return render_template('admin/admin_dashboard_simple.html',
                             admin_name=session['admin'].get('username', 'Admin'),
                             now=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                             total_clients=0,
                             active_clients=0)

# System Health Page
@admin_bp.route('/system-health')
@admin_required
def system_health():
    """System health dashboard"""
    try:
        # Get current admin info
        admin_name = session['admin'].get('username', 'Admin')
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        if not MONGO_AVAILABLE:
            # Demo data if MongoDB not available
            return render_template('admin/system_health.html',
                                 admin_name=admin_name,
                                 now=now,
                                 health_status={
                                     'database': {
                                         'path': '/data/db',
                                         'exists': False,
                                         'size_mb': 0
                                     },
                                     'compliance': {
                                         'total_clients': 0,
                                         'active_clients': 0,
                                         'clients_with_folders': 0,
                                         'compliance_rate': 0,
                                         'next_archive_date': (datetime.now() + timedelta(days=7)).strftime('%Y-%m-%d')
                                     },
                                     'clients_data_folder': {
                                         'path': '/data/clients',
                                         'exists': False,
                                         'size_mb': 0
                                     },
                                     'archive_folder': {
                                         'path': '/data/archive',
                                         'exists': False,
                                         'size_mb': 0
                                     }
                                 })

        # Get MongoDB database info
        db = get_db()

        # Try to get dbstats
        try:
            db_stats = db.command('dbstats')
            db_size_mb = db_stats['dataSize'] / (1024 * 1024)
            db_exists = True
        except Exception as e:
            print(f"Error getting dbstats: {str(e)}")
            db_size_mb = 0
            db_exists = False

        # Get compliance data
        users_collection = get_collection('users')
        total_clients = users_collection.count_documents({})
        active_clients = users_collection.count_documents({'status': 'active'})

        # Check clients with folders
        clients_with_folders = 0
        import os
        folder_path = '/data/clients'
        if os.path.exists(folder_path):
            # Count client folders
            try:
                client_folders = [d for d in os.listdir(folder_path) 
                                if os.path.isdir(os.path.join(folder_path, d))]
                clients_with_folders = len(client_folders)
            except Exception as e:
                print(f"Error reading client folders: {str(e)}")

        # Calculate compliance rate
        compliance_rate = 0
        if active_clients > 0:
            compliance_rate = round((clients_with_folders / active_clients) * 100, 2)

        # Check folder sizes
        def get_folder_size(folder_path):
            total_size = 0
            if os.path.exists(folder_path):
                for dirpath, dirnames, filenames in os.walk(folder_path):
                    for f in filenames:
                        fp = os.path.join(dirpath, f)
                        if os.path.exists(fp):
                            total_size += os.path.getsize(fp)
            return round(total_size / (1024 * 1024), 2)  # MB

        clients_folder_size = get_folder_size('/data/clients')
        archive_folder_size = get_folder_size('/data/archive')

        health_status = {
            'database': {
                'path': '/data/db',
                'exists': db_exists,
                'size_mb': round(db_size_mb, 2)
            },
            'compliance': {
                'total_clients': total_clients,
                'active_clients': active_clients,
                'clients_with_folders': clients_with_folders,
                'compliance_rate': compliance_rate,
                'next_archive_date': (datetime.now() + timedelta(days=7)).strftime('%Y-%m-%d')
            },
            'clients_data_folder': {
                'path': '/data/clients',
                'exists': os.path.exists('/data/clients'),
                'size_mb': clients_folder_size
            },
            'archive_folder': {
                'path': '/data/archive',
                'exists': os.path.exists('/data/archive'),
                'size_mb': archive_folder_size
            }
        }

        return render_template('admin/system_health.html', 
                             admin_name=admin_name,
                             now=now,
                             health_status=health_status)

    except Exception as e:
        print(f"Error loading system health: {str(e)}")
        import traceback
        traceback.print_exc()
        return render_template('admin/system_health.html',
                             admin_name=session['admin'].get('username', 'Admin'),
                             now=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                             health_status={
                                 'database': {'status': f'Error: {str(e)}'},
                                 'compliance': {'compliance_rate': 0},
                                 'clients_data_folder': {'exists': False},
                                 'archive_folder': {'exists': False}
                             })
# Delete Client
@admin_bp.route('/delete-client/<client_id>')
@admin_required
def delete_client(client_id):
    """Delete client"""
    try:
        if not MONGO_AVAILABLE:
            flash('MongoDB not available', 'error')
            return redirect(url_for('admin.dashboard'))

        users_collection = get_collection('users')

        # Get client info before deletion
        client = users_collection.find_one({'_id': ObjectId(client_id)})

        if not client:
            flash('Client not found', 'error')
            return redirect(url_for('admin.dashboard'))

        result = users_collection.delete_one({'_id': ObjectId(client_id)})

        if result.deleted_count > 0:
            log_audit('delete_client', f'Deleted client: {client.get("name")}', 'warning')
            flash(f'Client {client.get("name")} deleted successfully!', 'success')
        else:
            flash('Failed to delete client', 'error')

        return redirect(url_for('admin.dashboard'))

    except Exception as e:
        flash(f'Error deleting client: {str(e)}', 'error')
        return redirect(url_for('admin.dashboard'))

# Toggle Client Status
@admin_bp.route('/toggle-status/<client_id>')
@admin_required
def toggle_status(client_id):
    """Toggle client active/inactive status"""
    try:
        if not MONGO_AVAILABLE:
            flash('MongoDB not available', 'error')
            return redirect(url_for('admin.dashboard'))

        users_collection = get_collection('users')

        client = users_collection.find_one({'_id': ObjectId(client_id)})

        if not client:
            flash('Client not found', 'error')
            return redirect(url_for('admin.dashboard'))

        current_status = client.get('status', 'active')
        new_status = 'inactive' if current_status == 'active' else 'active'

        users_collection.update_one(
            {'_id': ObjectId(client_id)},
            {'$set': {'status': new_status, 'updated_at': datetime.utcnow()}}
        )

        log_audit('toggle_status', f'Toggled status for {client.get("name")}: {current_status} -> {new_status}', 'info')
        flash(f'Client {client.get("name")} status changed to {new_status}!', 'success')

        return redirect(url_for('admin.dashboard'))

    except Exception as e:
        flash(f'Error toggling status: {str(e)}', 'error')
        return redirect(url_for('admin.dashboard'))

# Reset Password
@admin_bp.route('/reset-password/<client_id>', methods=['POST'])
@admin_required
def reset_password(client_id):
    """Reset client password"""
    try:
        new_password = request.form.get('new_password')

        if not new_password or len(new_password) < 6:
            flash('Password must be at least 6 characters!', 'error')
            return redirect(url_for('admin.dashboard'))

        if not MONGO_AVAILABLE:
            flash('MongoDB not available', 'error')
            return redirect(url_for('admin.dashboard'))

        users_collection = get_collection('users')

        client = users_collection.find_one({'_id': ObjectId(client_id)})

        if not client:
            flash('Client not found', 'error')
            return redirect(url_for('admin.dashboard'))

        # Hash new password
        hashed_password = bcrypt.hashpw(new_password.encode('utf-8'), bcrypt.gensalt())

        users_collection.update_one(
            {'_id': ObjectId(client_id)},
            {'$set': {'password_hash': hashed_password.decode('utf-8'), 'updated_at': datetime.utcnow()}}
        )

        log_audit('reset_password', f'Reset password for {client.get("name")}', 'info')
        flash(f'Password reset for {client.get("name")}!', 'success')

        return redirect(url_for('admin.dashboard'))

    except Exception as e:
        flash(f'Error resetting password: {str(e)}', 'error')
        return redirect(url_for('admin.dashboard'))

# ==================== API ROUTES ====================

# Get All Users
@admin_bp.route('/api/users')
@admin_required
def get_users():
    try:
        if not MONGO_AVAILABLE:
            return jsonify({
                'success': False,
                'message': 'MongoDB not available'
            }), 500

        page = int(request.args.get('page', 1))
        limit = int(request.args.get('limit', 10))
        skip = (page - 1) * limit

        users_collection = get_collection('users')

        # Get total count
        total_users = users_collection.count_documents({})

        # Get users with pagination
        users = list(users_collection.find({}).skip(skip).limit(limit).sort('created_at', -1))

        # Convert ObjectId to string for JSON serialization
        for user in users:
            user['_id'] = str(user['_id'])
            if 'created_at' in user and isinstance(user['created_at'], datetime):
                user['created_at'] = user['created_at'].isoformat()

        total_pages = (total_users + limit - 1) // limit

        # Get stats
        stats = {
            'totalUsers': total_users,
            'activeTraders': users_collection.count_documents({'role': 'trader', 'status': 'active'}),
            'todayPnL': 0,
            'totalVolume': 0
        }

        return jsonify({
            'success': True,
            'users': users,
            'currentPage': page,
            'totalPages': total_pages,
            'total': total_users,
            'stats': stats
        })

    except Exception as e:
        log_audit('get_users_error', f'Error getting users: {str(e)}', 'error')
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500

# Create New User
@admin_bp.route('/api/users', methods=['POST'])
@admin_required
def create_user():
    try:
        if not MONGO_AVAILABLE:
            return jsonify({
                'success': False,
                'message': 'MongoDB not available'
            }), 500

        data = request.get_json()
        username = data.get('username')
        email = data.get('email')
        password = data.get('password')
        role = data.get('role', 'user')
        name = data.get('name', '')

        users_collection = get_collection('users')

        # Check if user exists
        existing_user = users_collection.find_one({
            '$or': [
                {'email': email},
                {'username': username}
            ]
        })

        if existing_user:
            return jsonify({
                'success': False,
                'message': 'User already exists'
            }), 400

        # Hash password
        hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())

        # Create user document
        user_data = {
            'username': username,
            'email': email,
            'name': name,
            'password_hash': hashed_password.decode('utf-8'),
            'role': role,
            'status': 'active',
            'client_code': f"CL{users_collection.count_documents({}) + 1:04d}",
            'created_at': datetime.utcnow(),
            'updated_at': datetime.utcnow()
        }

        # Insert user
        result = users_collection.insert_one(user_data)

        log_audit('create_user', f'Created user: {username} ({email})', 'info')

        return jsonify({
            'success': True,
            'message': 'User created successfully',
            'user_id': str(result.inserted_id)
        })

    except Exception as e:
        log_audit('create_user_error', f'Error creating user: {str(e)}', 'error')
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500

# Update User
@admin_bp.route('/api/users/<user_id>', methods=['PUT'])
@admin_required
def update_user(user_id):
    try:
        if not MONGO_AVAILABLE:
            return jsonify({
                'success': False,
                'message': 'MongoDB not available'
            }), 500

        data = request.get_json()

        users_collection = get_collection('users')

        # Update user
        update_data = {
            'updated_at': datetime.utcnow()
        }

        # Add fields if they exist in request
        fields = ['username', 'email', 'role', 'status', 'name', 'phone', 
                  'investment_amount', 'current_balance', 'total_profit',
                  'pan_number', 'aadhaar_number', 'bot_active', 
                  'risk_profile_completed', 'kyc_verified']

        for field in fields:
            if field in data:
                update_data[field] = data[field]

        result = users_collection.update_one(
            {'_id': ObjectId(user_id)},
            {'$set': update_data}
        )

        if result.modified_count > 0:
            log_audit('update_user', f'Updated user: {user_id}', 'info')
            return jsonify({
                'success': True,
                'message': 'User updated successfully'
            })
        else:
            return jsonify({
                'success': False,
                'message': 'User not found or no changes made'
            }), 404

    except Exception as e:
        log_audit('update_user_error', f'Error updating user: {str(e)}', 'error')
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500

# Delete User
@admin_bp.route('/api/users/<user_id>', methods=['DELETE'])
@admin_required
def delete_user_api(user_id):
    try:
        if not MONGO_AVAILABLE:
            return jsonify({
                'success': False,
                'message': 'MongoDB not available'
            }), 500

        users_collection = get_collection('users')

        # Get user info before deletion for audit
        user = users_collection.find_one({'_id': ObjectId(user_id)})

        result = users_collection.delete_one({'_id': ObjectId(user_id)})

        if result.deleted_count > 0:
            log_audit('delete_user', f'Deleted user: {user.get("username") if user else user_id}', 'warning')
            return jsonify({
                'success': True,
                'message': 'User deleted successfully'
            })
        else:
            return jsonify({
                'success': False,
                'message': 'User not found'
            }), 404

    except Exception as e:
        log_audit('delete_user_error', f'Error deleting user: {str(e)}', 'error')
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500

# Get Client Details
@admin_bp.route('/api/client/<client_code>')
@admin_required
def get_client_details(client_code):
    try:
        users_collection = get_collection('users')
        client = users_collection.find_one({'client_code': client_code})

        if not client:
            return jsonify({
                'success': False,
                'message': 'Client not found'
            }), 404

        # Convert ObjectId to string
        client['_id'] = str(client['_id'])

        # Get virtual positions (if exists)
        virtual_positions = []
        virtual_count = 0
        virtual_total_pnl = 0

        # Get real positions (if exists)
        real_positions = []
        real_count = 0
        real_total_pnl = 0

        return jsonify({
            'success': True,
            'client': client,
            'virtual_positions': virtual_positions,
            'virtual_count': virtual_count,
            'virtual_total_pnl': virtual_total_pnl,
            'real_positions': real_positions,
            'real_count': real_count,
            'real_total_pnl': real_total_pnl
        })

    except Exception as e:
        log_audit('get_client_error', f'Error getting client: {str(e)}', 'error')
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500

# System Status API
@admin_bp.route('/api/system-status')
@admin_required
def system_status():
    try:
        # Get system metrics
        cpu_percent = psutil.cpu_percent(interval=1)
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage('/')

        # Get MongoDB connection status
        if MONGO_AVAILABLE:
            try:
                db = get_db()
                if db:
                    db.command('ping')
                    db_status = 'connected'

                    # Get some stats
                    users_collection = get_collection('users')
                    trades_collection = get_collection('trades')

                    db_stats = {
                        'connections': db.command('serverStatus')['connections']['current'],
                        'collections': len(db.list_collection_names()),
                        'users': users_collection.count_documents({}),
                        'trades': trades_collection.count_documents({})
                    }
                else:
                    db_status = 'disconnected'
                    db_stats = {}
            except Exception as e:
                db_status = f'disconnected: {str(e)}'
                db_stats = {}
        else:
            db_status = 'module not available'
            db_stats = {}

        # Get uptime
        uptime = str(datetime.now() - datetime.fromtimestamp(psutil.boot_time()))

        status_data = {
            'health': {
                'status': 'healthy' if cpu_percent < 80 and memory.percent < 80 else 'warning',
                'uptime': uptime,
                'memory': f'{memory.percent}%',
                'cpu': f'{cpu_percent}%',
                'disk': f'{disk.percent}%'
            },
            'database': {
                'status': db_status,
                'stats': db_stats,
                'lastBackup': 'Not configured'
            },
            'cache': {
                'status': 'active',
                'hitRate': 'N/A',
                'memoryUsed': 'N/A'
            }
        }

        return jsonify({
            'success': True,
            **status_data
        })

    except Exception as e:
        log_audit('system_status_error', f'Error getting system status: {str(e)}', 'error')
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500

# Trades API
@admin_bp.route('/api/trades', methods=['GET'])
@admin_required
def get_trades():
    """Get all trades for admin dashboard"""
    try:
        page = int(request.args.get('page', 1))
        limit = int(request.args.get('limit', 10))
        skip = (page - 1) * limit

        if not MONGO_AVAILABLE:
            # Return demo data
            demo_trades = [
                {
                    'id': '1',
                    'username': 'trader1',
                    'instrument_symbol': 'NIFTY50',
                    'trade_type': 'BUY',
                    'quantity': 100,
                    'price': 22500.50,
                    'profit_loss': 1500.25,
                    'timestamp': datetime.utcnow().isoformat()
                },
                {
                    'id': '2',
                    'username': 'trader2',
                    'instrument_symbol': 'BANKNIFTY',
                    'trade_type': 'SELL',
                    'quantity': 50,
                    'price': 47500.75,
                    'profit_loss': -750.50,
                    'timestamp': (datetime.utcnow() - timedelta(hours=1)).isoformat()
                }
            ]

            return jsonify({
                'success': True,
                'trades': demo_trades,
                'totalPages': 1,
                'page': page,
                'total': len(demo_trades)
            })

        trades_collection = get_collection('trades')
        users_collection = get_collection('users')

        # Get total count
        total_trades = trades_collection.count_documents({})

        # Get trades with pagination
        trades = list(trades_collection.find({})
                     .skip(skip)
                     .limit(limit)
                     .sort('timestamp', -1))

        # Format trades with user info
        formatted_trades = []
        for trade in trades:
            # Get user info
            user = users_collection.find_one({'_id': trade.get('user_id')})

            formatted_trades.append({
                'id': str(trade['_id']),
                'username': user.get('username', 'Unknown') if user else 'Unknown',
                'instrument_symbol': trade.get('symbol', 'Unknown'),
                'trade_type': trade.get('action', 'BUY'),
                'quantity': trade.get('quantity', 0),
                'price': float(trade.get('price', 0)),
                'profit_loss': float(trade.get('pnl', 0)),
                'timestamp': trade.get('trade_time', datetime.utcnow()).isoformat()
            })

        total_pages = (total_trades + limit - 1) // limit

        return jsonify({
            'success': True,
            'trades': formatted_trades,
            'currentPage': page,
            'totalPages': total_pages,
            'total': total_trades
        })

    except Exception as e:
        log_audit('get_trades_error', f'Error getting trades: {str(e)}', 'error')
        return jsonify({
            'success': False,
            'message': str(e),
            'trades': []
        }), 500

# Instruments API
@admin_bp.route('/api/instruments', methods=['GET'])
@admin_required
def get_instruments():
    """Get all trading instruments"""
    try:
        if not MONGO_AVAILABLE:
            # Return demo data
            demo_instruments = [
                {
                    'symbol': 'NIFTY50',
                    'name': 'Nifty 50 Index',
                    'type': 'index',
                    'exchange': 'NSE',
                    'current_price': 22550.75,
                    'status': 'active'
                },
                {
                    'symbol': 'BANKNIFTY',
                    'name': 'Bank Nifty Index',
                    'type': 'index',
                    'exchange': 'NSE',
                    'current_price': 47580.25,
                    'status': 'active'
                },
                {
                    'symbol': 'RELIANCE',
                    'name': 'Reliance Industries Ltd',
                    'type': 'stock',
                    'exchange': 'NSE',
                    'current_price': 2850.50,
                    'status': 'active'
                }
            ]

            return jsonify({
                'success': True,
                'instruments': demo_instruments
            })

        instruments_collection = get_collection('instruments')

        instruments = list(instruments_collection.find({})
                          .sort('symbol', 1))

        # Format instruments
        formatted_instruments = []
        for instrument in instruments:
            formatted_instruments.append({
                'symbol': instrument.get('symbol', ''),
                'name': instrument.get('name', ''),
                'type': instrument.get('type', 'stock'),
                'exchange': instrument.get('exchange', 'NSE'),
                'current_price': float(instrument.get('current_price', 0)),
                'status': instrument.get('status', 'active')
            })

        return jsonify({
            'success': True,
            'instruments': formatted_instruments
        })

    except Exception as e:
        log_audit('get_instruments_error', f'Error getting instruments: {str(e)}', 'error')
        return jsonify({
            'success': False,
            'message': str(e),
            'instruments': []
        }), 500

# ==================== GLOBAL EMERGENCY EXIT ====================

@admin_bp.route('/global-emergency-exit', methods=['POST'])
@admin_required
def global_emergency_exit():
    """Close all positions and stop all bots for ALL clients"""
    try:
        print("🚨 GLOBAL EMERGENCY EXIT triggered by admin")

        if not MONGO_AVAILABLE:
            return jsonify({
                'status': 'error',
                'message': 'MongoDB not available'
            }), 500

        users_collection = get_collection('users')

        # Get all active clients
        active_clients = list(users_collection.find({'status': 'active'}))

        clients_processed = 0
        positions_closed = 0
        bots_stopped = 0

        for client in active_clients:
            try:
                client_id = str(client['_id'])
                client_code = client.get('client_code', 'UNKNOWN')
                client_email = client.get('email', '')

                # 1. Check if client has state.json
                import os
                import json

                # Format client folder name
                client_folder = client_email.replace('@', '_at_').replace('.', '_')
                state_file_path = f'clients/{client_folder}/state.json'

                # 2. Set manual_exit flag if position exists
                if os.path.exists(state_file_path):
                    with open(state_file_path, 'r') as f:
                        state_data = json.load(f)

                    if state_data.get('position_open'):
                        # Set manual_exit flag
                        state_data['manual_exit'] = True
                        state_data['updated_at'] = datetime.now().isoformat()

                        with open(state_file_path, 'w') as f:
                            json.dump(state_data, f, indent=4)

                        positions_closed += 1
                        print(f"✅ Set manual_exit for {client_code}")

                # 3. Stop bot in config.json
                config_file_path = f'clients/{client_folder}/config.json'
                if os.path.exists(config_file_path):
                    with open(config_file_path, 'r') as f:
                        config_data = json.load(f)

                    if config_data.get('bot_active'):
                        config_data['bot_active'] = False
                        config_data['updated_at'] = datetime.now().isoformat()

                        with open(config_file_path, 'w') as f:
                            json.dump(config_data, f, indent=4)

                        bots_stopped += 1
                        print(f"✅ Stopped bot for {client_code}")

                # 4. Update MongoDB
                users_collection.update_one(
                    {'_id': client['_id']},
                    {'$set': {
                        'bot_active': False,
                        'updated_at': datetime.utcnow()
                    }}
                )

                clients_processed += 1

            except Exception as e:
                print(f"❌ Error processing client {client_code}: {str(e)}")
                continue

        # Log the action
        log_audit('global_emergency_exit',
                 f'Global exit executed: {clients_processed} clients, {positions_closed} positions, {bots_stopped} bots',
                 'critical')

        return jsonify({
            'status': 'success',
            'message': 'Global emergency exit executed',
            'clients_processed': clients_processed,
            'positions_closed': positions_closed,
            'bots_stopped': bots_stopped,
            'timestamp': datetime.now().isoformat()
        })

    except Exception as e:
        print(f"❌ Global emergency exit error: {str(e)}")
        import traceback
        traceback.print_exc()

        return jsonify({
            'status': 'error',
            'message': str(e)
        }), 500

# ==================== CLIENT DETAILS PAGE ====================

@admin_bp.route('/client/<client_code>')
@admin_required
def client_detail(client_code):
    """Client detail page with all information"""
    try:
        if not MONGO_AVAILABLE:
            flash('MongoDB not available', 'error')
            return redirect(url_for('admin.dashboard'))

        users_collection = get_collection('users')
        client = users_collection.find_one({'client_code': client_code})

        if not client:
            flash('Client not found', 'error')
            return redirect(url_for('admin.dashboard'))

        # Format client data
        client_data = {
            'id': str(client['_id']),
            'name': client.get('name', 'Unknown'),
            'email': client.get('email', ''),
            'client_code': client.get('client_code', 'N/A'),
            'phone': client.get('phone', ''),
            'pan_number': client.get('pan_number', ''),
            'expiry': client.get('expiry_date', '').strftime('%Y-%m-%d') if client.get('expiry_date') else '',
            'active': 1 if client.get('status') == 'active' else 0,
            'bot_active': 1 if client.get('bot_active') else 0,
            'created_at': client.get('created_at', datetime.utcnow()).strftime('%Y-%m-%d %H:%M:%S'),
            'investment_amount': client.get('investment_amount', 0),
            'current_balance': client.get('current_balance', 0),
            'total_profit': client.get('total_profit', 0)
        }

        # Get stats (you'll need to implement these collections)
        stats = {
            'total_advisories': 0,
            'total_trades': 0,
            'open_trades': 0,
            'closed_trades': 0,
            'total_fees': 0
        }

        # Get portfolio data
        portfolio = {
            'total_investment': client.get('investment_amount', 0),
            'current_value': client.get('current_balance', 0),
            'total_pnl': client.get('total_profit', 0),
            'pnl_percentage': (client.get('total_profit', 0) / client.get('investment_amount', 1)) * 100 if client.get('investment_amount', 0) > 0 else 0,
            'win_rate': 0
        }

        # Get advisories (if you have advisories collection)
        advisories = []

        # Get trades (if you have trades collection)
        trades = []

        # Get payments (if you have payments collection)
        payments = []

        # Get communications (if you have communications collection)
        communications = []

        # Get SEBI compliance data
        compliance_data = get_sebi_compliance_data(client_code)

        # Document count
        doc_count = 0

        return render_template('admin/client_detail.html',
                             admin_name=session['admin'].get('username', 'Admin'),
                             client=client_data,
                             stats=stats,
                             portfolio=portfolio,
                             advisories=advisories,
                             trades=trades,
                             payments=payments,
                             communications=communications,
                             compliance_data=compliance_data,
                             doc_count=doc_count,
                             now=datetime.now().strftime('%Y-%m-%d %H:%M:%S'))

    except Exception as e:
        print(f"Error loading client details: {str(e)}")
        flash(f'Error loading client details: {str(e)}', 'error')
        return redirect(url_for('admin.dashboard'))

def get_sebi_compliance_data(client_code):
    """Get SEBI compliance data for client"""
    try:
        # Check if client has data folder
        import os
        folder_path = f'/data/clients/{client_code}'

        has_folder = os.path.exists(folder_path)
        folder_size = 0
        folder_contents = []
        categories = {}

        if has_folder:
            # Calculate folder size
            total_size = 0
            for dirpath, dirnames, filenames in os.walk(folder_path):
                for f in filenames:
                    fp = os.path.join(dirpath, f)
                    if os.path.exists(fp):
                        total_size += os.path.getsize(fp)

            folder_size = round(total_size / (1024 * 1024), 2)  # MB

            # Get folder structure (first 20 items)
            for root, dirs, files in os.walk(folder_path):
                level = root.replace(folder_path, '').count(os.sep)
                indent = ' ' * 4 * level
                folder_contents.append(f'{indent}{os.path.basename(root)}/')
                subindent = ' ' * 4 * (level + 1)
                for f in files[:10]:  # Limit to 10 files per folder
                    folder_contents.append(f'{subindent}{f}')
                if len(folder_contents) > 50:  # Limit total items
                    folder_contents.append(f'{subindent}... and more')
                    break

        # Calculate retention years
        users_collection = get_collection('users')
        client = users_collection.find_one({'client_code': client_code})

        created_date = client.get('created_at', datetime.utcnow())
        if isinstance(created_date, str):
            created_date = datetime.fromisoformat(created_date.replace('Z', '+00:00'))

        retention_years = (datetime.utcnow() - created_date).days / 365.25

        # Calculate SEBI expiry (5 years from creation)
        sebi_expiry = created_date + timedelta(days=5*365)

        # Days remaining
        days_remaining = (sebi_expiry - datetime.utcnow()).days

        # Next auto-archive (last day of current month)
        today = datetime.now()
        if today.month == 12:
            next_archive = datetime(today.year + 1, 1, 31)
        else:
            next_archive = datetime(today.year, today.month + 1, 1) - timedelta(days=1)

        return {
            'has_folder': has_folder,
            'folder_size': folder_size,
            'folder_contents': folder_contents[:20],  # Limit to 20 items
            'retention_years': round(retention_years, 1),
            'sebi_compliant': retention_years >= 5,
            'created_date': created_date.strftime('%Y-%m-%d'),
            'sebi_expiry': sebi_expiry.strftime('%Y-%m-%d'),
            'days_remaining': days_remaining,
            'next_archive': next_archive.strftime('%Y-%m-%d'),
            'last_archive': None,  # You would get this from your archives collection
            'categories': {
                'Account_Statements': {'files': 12, 'size': 5.2, 'retention': '5 years'},
                'Trade_Confirmations': {'files': 45, 'size': 8.7, 'retention': '5 years'},
                'KYC_Documents': {'files': 8, 'size': 3.1, 'retention': 'Permanent'},
                'Portfolio_Reports': {'files': 24, 'size': 12.5, 'retention': '5 years'},
                'Communication_Records': {'files': 36, 'size': 4.8, 'retention': '5 years'}
            }
        }

    except Exception as e:
        print(f"Error getting compliance data: {str(e)}")
        return {
            'has_folder': False,
            'folder_size': 0,
            'folder_contents': [],
            'retention_years': 0,
            'sebi_compliant': False,
            'created_date': 'Unknown',
            'sebi_expiry': 'Unknown',
            'days_remaining': 0,
            'next_archive': 'Not scheduled',
            'last_archive': None,
            'categories': {}
        }

# ==================== CLIENT DATA FOLDER PAGE ====================

@admin_bp.route('/client/<client_code>/data-folder')
@admin_required
def client_data_folder_detailed(client_code):
    """Professional client data folder management page"""
    try:
        if not MONGO_AVAILABLE:
            flash('MongoDB not available', 'error')
            return redirect(url_for('admin.dashboard'))

        users_collection = get_collection('users')
        client = users_collection.find_one({'client_code': client_code})

        if not client:
            flash('Client not found', 'error')
            return redirect(url_for('admin.dashboard'))

        client_name = client.get('name', 'Unknown')
        client_id = str(client['_id'])

        # Get folder information
        import os
        import shutil
        from pathlib import Path

        folder_path = f'/data/clients/{client_code}'

        # Check if folder exists
        folder_exists = os.path.exists(folder_path)

        # Get folder info
        folder_info = {
            'status': 'Active' if folder_exists else 'Not Created',
            'path': folder_path,
            'data_categories': 0,
            'size_mb': 0
        }

        # Get folder contents
        folder_contents = []

        # Get data categories
        data_categories = []

        if folder_exists:
            # Calculate folder size
            total_size = 0
            for dirpath, dirnames, filenames in os.walk(folder_path):
                for f in filenames:
                    fp = os.path.join(dirpath, f)
                    if os.path.exists(fp):
                        total_size += os.path.getsize(fp)

            folder_info['size_mb'] = round(total_size / (1024 * 1024), 2)  # MB

            # Get folder structure
            folder_contents = get_folder_structure(folder_path)

            # Count data categories (folders)
            try:
                data_categories_list = [d for d in os.listdir(folder_path) 
                                      if os.path.isdir(os.path.join(folder_path, d))]
                folder_info['data_categories'] = len(data_categories_list)

                # Get category details
                for category in data_categories_list[:10]:  # Limit to 10 categories
                    cat_path = os.path.join(folder_path, category)
                    files_count = 0
                    cat_size = 0

                    for root, dirs, files in os.walk(cat_path):
                        files_count += len(files)
                        for f in files:
                            fp = os.path.join(root, f)
                            if os.path.exists(fp):
                                cat_size += os.path.getsize(fp)

                    data_categories.append({
                        'name': category.replace('_', ' ').title(),
                        'files': files_count,
                        'size_mb': round(cat_size / (1024 * 1024), 2),
                        'path': cat_path
                    })
            except Exception as e:
                print(f"Error reading categories: {str(e)}")

        # Get retention information
        retention_info = get_client_retention_info(client)

        return render_template('admin/client_data_folder_detailed.html',
                             admin_name=session['admin'].get('username', 'Admin'),
                             client_name=client_name,
                             client_code=client_code,
                             client_id=client_id,
                             folder_path=folder_path,
                             folder_exists=folder_exists,
                             folder_info=folder_info,
                             folder_contents=folder_contents,
                             data_categories=data_categories,
                             retention_info=retention_info,
                             now=datetime.now().strftime('%Y-%m-%d %H:%M:%S'))

    except Exception as e:
        print(f"Error loading data folder: {str(e)}")
        flash(f'Error loading data folder: {str(e)}', 'error')
        return redirect(url_for('admin.client_detail', client_code=client_code))

def get_folder_structure(folder_path, max_depth=3, max_items=50):
    """Get formatted folder structure"""
    try:
        import os
        from pathlib import Path

        if not os.path.exists(folder_path):
            return ["No folder found"]

        structure = []

        def add_to_structure(current_path, indent_level=0, current_depth=0):
            if current_depth >= max_depth or len(structure) >= max_items:
                if len(structure) < max_items:
                    structure.append("  " * indent_level + "...")
                return

            try:
                items = sorted(os.listdir(current_path))
                for item in items[:20]:  # Limit items per directory
                    if len(structure) >= max_items:
                        structure.append("  " * indent_level + "...")
                        break

                    item_path = os.path.join(current_path, item)
                    prefix = "  " * indent_level

                    if os.path.isdir(item_path):
                        structure.append(f"{prefix}├── {item}/")
                        add_to_structure(item_path, indent_level + 1, current_depth + 1)
                    else:
                        structure.append(f"{prefix}├── {item}")

            except PermissionError:
                structure.append("  " * indent_level + "├── [Access Denied]")
            except Exception as e:
                structure.append("  " * indent_level + f"├── [Error: {str(e)}]")

        # Add root
        structure.append(f"📁 {os.path.basename(folder_path)}/")
        add_to_structure(folder_path, 0, 0)

        return structure[:max_items]

    except Exception as e:
        return [f"Error: {str(e)}"]

def get_client_retention_info(client):
    """Get SEBI retention information for client"""
    try:
        created_date = client.get('created_at', datetime.utcnow())
        if isinstance(created_date, str):
            created_date = datetime.fromisoformat(created_date.replace('Z', '+00:00'))

        # Calculate retention years
        retention_days = (datetime.utcnow() - created_date).days
        retention_years = retention_days / 365.25

        # SEBI expiry (5 years from creation)
        sebi_expiry = created_date + timedelta(days=5*365)

        # Days remaining for SEBI compliance
        days_remaining = (sebi_expiry - datetime.utcnow()).days
        years_remaining = max(0, days_remaining / 365.25)

        # Check if SEBI compliant
        sebi_compliant = retention_years >= 5

        return {
            'created_date': created_date.strftime('%Y-%m-%d'),
            'retention_years': round(retention_years, 1),
            'sebi_expiry': sebi_expiry.strftime('%Y-%m-%d'),
            'years_remaining': round(years_remaining, 1),
            'sebi_compliant': sebi_compliant,
            'days_remaining': days_remaining
        }

    except Exception as e:
        print(f"Error calculating retention: {str(e)}")
        return {
            'created_date': 'Unknown',
            'retention_years': 0,
            'sebi_expiry': 'Unknown',
            'years_remaining': 0,
            'sebi_compliant': False,
            'days_remaining': 0
        }

# ==================== CREATE ALL FOLDERS ROUTE ====================

@admin_bp.route('/create-all-folders')
@admin_required
def create_all_folders():
    """Create data folders for all active clients"""
    try:
        import os
        from pathlib import Path

        if not MONGO_AVAILABLE:
            flash('MongoDB not available', 'error')
            return redirect(url_for('admin.system_health'))

        users_collection = get_collection('users')

        # Get all active clients
        active_clients = list(users_collection.find({'status': 'active'}))

        created_count = 0
        already_exists = 0

        for client in active_clients:
            client_code = client.get('client_code')
            if not client_code:
                # Generate client code if missing
                client_code = f"CL{users_collection.count_documents({}) + 1:04d}"
                users_collection.update_one(
                    {'_id': client['_id']},
                    {'$set': {'client_code': client_code, 'updated_at': datetime.utcnow()}}
                )

            # Use local folder instead of /data (which might be read-only)
            # Create in current working directory or temp directory
            import tempfile

            # Option 1: Use temp directory (always writable)
            temp_dir = tempfile.gettempdir()
            folder_path = os.path.join(temp_dir, 'finsutra_clients', client_code)

            # Option 2: Use local 'data' folder in project directory
            project_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            local_data_dir = os.path.join(project_dir, 'data', 'clients')
            folder_path = os.path.join(local_data_dir, client_code)

            # Create directory if it doesn't exist
            os.makedirs(folder_path, exist_ok=True)

            if not os.path.exists(folder_path):
                # Create main folder
                os.makedirs(folder_path, exist_ok=True)

                # Create SEBI compliance subfolders
                sebi_folders = [
                    'Account_Statements',
                    'Trade_Confirmations',
                    'Contract_Notes',
                    'Portfolio_Holdings',
                    'KYC_Documents',
                    'Communication_Records',
                    'Advisory_Records',
                    'Payment_Records',
                    'Compliance_Reports',
                    'Audit_Trail'
                ]

                for folder in sebi_folders:
                    os.makedirs(os.path.join(folder_path, folder), exist_ok=True)

                # Create README file
                readme_content = f"""# CLIENT DATA FOLDER - {client_code}

## Client Information:
- Name: {client.get('name', 'Unknown')}
- Email: {client.get('email', '')}
- Created: {client.get('created_at', datetime.utcnow()).strftime('%Y-%m-%d')}

## SEBI Compliance Data Retention
All data retained for minimum 5 years as per SEBI regulations.

## Folder Structure:
1. Account_Statements/ - Monthly account statements
2. Trade_Confirmations/ - Trade execution confirmations
3. Contract_Notes/ - Contract notes and trade details
4. Portfolio_Holdings/ - Portfolio snapshots
5. KYC_Documents/ - KYC and identity documents
6. Communication_Records/ - All client communications
7. Advisory_Records/ - Investment advisory records
8. Payment_Records/ - Payment receipts and invoices
9. Compliance_Reports/ - Compliance audit reports
10. Audit_Trail/ - System audit trails

Created on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
Created by: Admin System
"""

                readme_path = os.path.join(folder_path, 'README.md')
                with open(readme_path, 'w') as f:
                    f.write(readme_content)

                # Update database
                users_collection.update_one(
                    {'_id': client['_id']},
                    {'$set': {
                        'data_folder_created': True,
                        'client_code': client_code,
                        'updated_at': datetime.utcnow(),
                        'folder_path': folder_path  # Store the actual path
                    }}
                )

                created_count += 1
                print(f"✅ Created folder for client: {client_code} at {folder_path}")

            else:
                already_exists += 1

        # Log the action
        log_audit('create_all_folders', 
                 f'Created {created_count} folders, {already_exists} already existed', 
                 'info')

        # Show result message
        if created_count > 0:
            flash(f'✅ Successfully created data folders for {created_count} clients! Folders created in local directory.', 'success')
        else:
            flash(f'ℹ️ All active clients already have data folders ({already_exists} clients)', 'info')

        return redirect(url_for('admin.system_health'))

    except Exception as e:
        print(f"❌ Error creating folders: {str(e)}")
        import traceback
        traceback.print_exc()

        # Try alternative location
        try:
            # Try creating in user's home directory
            import tempfile
            temp_dir = tempfile.gettempdir()
            test_path = os.path.join(temp_dir, 'finsutra_test')
            os.makedirs(test_path, exist_ok=True)
            flash(f'⚠️ Using temporary directory: {temp_dir}', 'warning')
        except Exception as e2:
            print(f"Alternative also failed: {str(e2)}")

        flash(f'❌ Error creating folders: {str(e)}. Using temporary directory instead.', 'error')
        return redirect(url_for('admin.system_health'))

# ==================== COMPLIANCE DASHBOARD ====================

@admin_bp.route('/compliance')
@admin_required
def compliance_dashboard():
    """SEBI Compliance dashboard"""
    try:
        admin_name = session['admin'].get('username', 'Admin')
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        if not MONGO_AVAILABLE:
            # Demo data
            return render_template('admin/compliance_dashboard.html',
                                 admin_name=admin_name,
                                 now=now,
                                 total_clients=0,
                                 active_clients=0,
                                 clients_with_folders=0,
                                 compliance_rate=0,
                                 next_archive_date=(datetime.now() + timedelta(days=7)).strftime('%Y-%m-%d'))

        users_collection = get_collection('users')

        # Get compliance stats
        total_clients = users_collection.count_documents({})
        active_clients = users_collection.count_documents({'status': 'active'})

        # Count clients with folders
        clients_with_folders = users_collection.count_documents({'data_folder_created': True})

        # Calculate compliance rate
        compliance_rate = 0
        if active_clients > 0:
            compliance_rate = round((clients_with_folders / active_clients) * 100, 2)

        # Get client list for compliance
        clients_list = list(users_collection.find({}, {
            'name': 1,
            'client_code': 1,
            'status': 1,
            'data_folder_created': 1,
            'created_at': 1,
            'expiry_date': 1
        }).limit(50))

        # Format clients
        clients = []
        for client in clients_list:
            clients.append({
                'id': str(client['_id']),
                'name': client.get('name', 'Unknown'),
                'client_code': client.get('client_code', 'N/A'),
                'status': client.get('status', 'inactive'),
                'has_folder': client.get('data_folder_created', False),
                'created_at': client.get('created_at', datetime.utcnow()).strftime('%Y-%m-%d'),
                'expiry_date': client.get('expiry_date', '').strftime('%Y-%m-%d') if client.get('expiry_date') else 'N/A'
            })

        # Next archive date (last day of current month)
        today = datetime.now()
        if today.month == 12:
            next_archive = datetime(today.year + 1, 1, 31)
        else:
            next_archive = datetime(today.year, today.month + 1, 1) - timedelta(days=1)

        return render_template('admin/compliance_dashboard.html',
                             admin_name=admin_name,
                             now=now,
                             total_clients=total_clients,
                             active_clients=active_clients,
                             clients_with_folders=clients_with_folders,
                             compliance_rate=compliance_rate,
                             next_archive_date=next_archive.strftime('%Y-%m-%d'),
                             clients=clients)

    except Exception as e:
        print(f"Error loading compliance dashboard: {str(e)}")
        flash(f'Error loading compliance data: {str(e)}', 'error')
        return redirect(url_for('admin.dashboard'))

# ==================== CURRENT POSITION ROUTE ====================

@admin_bp.route('/client/<client_code>/current-position')
@admin_required
def client_current_position(client_code):
    """Show current live position for a client from state.json"""
    try:
        # 1. Client details fetch karo
        users_collection = get_collection('users')
        client = users_collection.find_one({'client_code': client_code})

        if not client:
            flash('Client not found', 'error')
            return redirect('/admin/dashboard')

        admin_name = session['admin'].get('username', 'Admin')
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        # 2. Client ka state.json file read karo - FIXED PATH
        import os
        import json

        # Get client email
        client_email = client['email']
        print(f"DEBUG: Client email: {client_email}")

        # CORRECT FORMAT: udipth@gmail.com -> udipth_at_gmail_com
        # Replace @ with _at_ and . with _
        client_folder = client_email.replace('@', '_at_').replace('.', '_')
        print(f"DEBUG: Client folder: {client_folder}")

        # Build correct paths
        state_file_path = f'clients/{client_folder}/state.json'
        config_file_path = f'clients/{client_folder}/config.json'

        print(f"DEBUG: Looking for state.json at: {state_file_path}")
        print(f"DEBUG: Looking for config.json at: {config_file_path}")

        position_data = None
        config_data = None

        # Check if state.json exists
        if os.path.exists(state_file_path):
            try:
                with open(state_file_path, 'r') as f:
                    position_data = json.load(f)
                print(f"✅ DEBUG: Successfully loaded state.json")
                print(f"DEBUG: position_open = {position_data.get('position_open')}")
                print(f"DEBUG: Full data sample: {list(position_data.keys())}")
            except Exception as e:
                print(f"❌ Error reading state.json: {str(e)}")
                position_data = {}
        else:
            print(f"❌ DEBUG: state.json NOT FOUND at {state_file_path}")
            # Check if directory exists
            if os.path.exists(f'clients/{client_folder}'):
                print(f"DEBUG: Folder exists but state.json missing")
                print(f"DEBUG: Folder contents: {os.listdir(f'clients/{client_folder}')}")
            else:
                print(f"DEBUG: Folder clients/{client_folder} doesn't exist")

        # Check if config.json exists
        if os.path.exists(config_file_path):
            try:
                with open(config_file_path, 'r') as f:
                    config_data = json.load(f)
                print(f"✅ DEBUG: Successfully loaded config.json")
            except Exception as e:
                print(f"❌ Error reading config.json: {str(e)}")
                config_data = {}
        else:
            print(f"❌ DEBUG: config.json NOT FOUND at {config_file_path}")

        # 3. Format position data for display
        position_info = {}
        if position_data:
            position_info = {
                'position_open': position_data.get('position_open', False),
                'entry_time': position_data.get('entry_time', 'N/A'),
                'entry_nifty': position_data.get('entry_nifty', 0),
                'buy_ce_strike': position_data.get('buy_ce_strike', 'N/A'),
                'buy_pe_strike': position_data.get('buy_pe_strike', 'N/A'),
                'short_ce_strike': position_data.get('short_ce_strike', 'N/A'),
                'short_pe_strike': position_data.get('short_pe_strike', 'N/A'),
                'buy_ce_premium': position_data.get('buy_ce_premium', 0),
                'buy_pe_premium': position_data.get('buy_pe_premium', 0),
                'sell_ce_premium': position_data.get('sell_ce_premium', 0),
                'sell_pe_premium': position_data.get('sell_pe_premium', 0),
                'entry_combined_premium': position_data.get('entry_combined_premium', 0),
                'current_mtm': position_data.get('current_mtm', 0),
                'realized_pnl': position_data.get('realized_pnl', 0),
                'total_trades': position_data.get('total_trades', 0),
                'winning_trades': position_data.get('winning_trades', 0),
                'current_expiry': position_data.get('current_expiry', 'N/A'),
                'real_vix_at_entry': position_data.get('real_vix_at_entry', 0),
                'ai_confidence_at_entry': position_data.get('ai_confidence_at_entry', 0),
                'last_action': position_data.get('last_action', 'N/A'),
                'last_action_time': position_data.get('last_action_time', 'N/A'),
                'updated_at': position_data.get('updated_at', 'N/A')
            }

            # DEBUG: Check what we got
            print(f"DEBUG: Final position_info['position_open'] = {position_info['position_open']}")
            print(f"DEBUG: Type = {type(position_info['position_open'])}")
            print(f"DEBUG: Boolean value = {bool(position_info['position_open'])}")
        else:
            position_info = {
                'position_open': False,
                'entry_time': 'N/A',
                'entry_nifty': 0,
                'buy_ce_strike': 'N/A',
                'buy_pe_strike': 'N/A',
                'short_ce_strike': 'N/A',
                'short_pe_strike': 'N/A',
                'buy_ce_premium': 0,
                'buy_pe_premium': 0,
                'sell_ce_premium': 0,
                'sell_pe_premium': 0,
                'entry_combined_premium': 0,
                'current_mtm': 0,
                'realized_pnl': 0,
                'total_trades': 0,
                'winning_trades': 0,
                'current_expiry': 'N/A',
                'real_vix_at_entry': 0,
                'ai_confidence_at_entry': 0,
                'last_action': 'No position data found',
                'last_action_time': 'N/A',
                'updated_at': 'N/A'
            }

        # 4. Bot info from config
        bot_info = {}
        if config_data:
            bot_info = {
                'bot_active': config_data.get('bot_active', False),
                'bot_status': config_data.get('bot_status', 'unknown'),
                'trade_mode': config_data.get('trade_mode', 'virtual'),
                'units': config_data.get('units', 1),
                'paper_trade': config_data.get('paper_trade', True),
                'broker': config_data.get('broker', 'none'),
                'broker_connected': config_data.get('broker_connected', False),
                'bot_started_at': config_data.get('bot_started_at', 'N/A')
            }
        else:
            bot_info = {
                'bot_active': False,
                'bot_status': 'unknown',
                'trade_mode': 'virtual',
                'units': 1,
                'paper_trade': True,
                'broker': 'none',
                'broker_connected': False,
                'bot_started_at': 'N/A'
            }

        # 5. Calculate time since entry
        time_since_entry = 'N/A'
        if position_info.get('entry_time') and position_info['entry_time'] != 'N/A':
            try:
                entry_time = datetime.fromisoformat(position_info['entry_time'].replace('Z', '+00:00'))
                current_time = datetime.now()
                diff = current_time - entry_time
                days = diff.days
                hours = diff.seconds // 3600
                minutes = (diff.seconds % 3600) // 60
                time_since_entry = f"{days}d {hours}h {minutes}m"
                print(f"DEBUG: Time since entry: {time_since_entry}")
            except Exception as e:
                time_since_entry = position_info['entry_time']
                print(f"DEBUG: Error calculating time: {str(e)}")

        # 6. Format client dict
        client_dict = {
            'name': client.get('name', 'Unknown'),
            'client_code': client.get('client_code', 'N/A'),
            'email': client.get('email', ''),
            'active': 1 if client.get('status') == 'active' else 0
        }

        # 7. Render template
        return render_template('admin/client_current_position.html',
                             admin_name=admin_name,
                             client=client_dict,
                             position_info=position_info,
                             bot_info=bot_info,
                             time_since_entry=time_since_entry,
                             now=now)

    except Exception as e:
        print(f"❌ Error loading current position: {str(e)}")
        import traceback
        traceback.print_exc()
        flash(f'Error loading current position: {str(e)}', 'error')
        return redirect('/admin/dashboard')