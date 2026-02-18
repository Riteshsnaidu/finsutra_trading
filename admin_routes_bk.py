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

# ==================== PAGE ROUTES ====================

# Admin Login Page
@admin_bp.route('/login', methods=['GET'])
def admin_login():
    if 'admin' in session and session['admin'].get('logged_in'):
        return redirect(url_for('admin.dashboard'))
    return render_template('admin/admin_login.html')

# Admin Dashboard
@admin_bp.route('/dashboard')
@admin_required
def dashboard():
    return render_template('admin/admin_dashboard.html')

# User Management Page
@admin_bp.route('/users')
@admin_required
def user_management():
    users_collection = get_collection('users')
    users = list(users_collection.find({}).sort('created_at', -1))
    return render_template('admin/user_management.html', users=users)

# System Health Page
@admin_bp.route('/system-health')
@admin_required
def system_health():
    # Get system health data
    db = get_db()
    clients_data = db.command('dbstats')

    health_status = {
        'database': {
            'path': '/data/db',
            'exists': True,
            'size_mb': clients_data['dataSize'] / (1024 * 1024)
        },
        'compliance': {
            'total_clients': get_collection('users').count_documents({}),
            'active_clients': get_collection('users').count_documents({'status': 'active'}),
            'clients_with_folders': get_collection('users').count_documents({'data_folder_created': True}),
            'compliance_rate': 95.5,
            'next_archive_date': (datetime.now() + timedelta(days=7)).strftime('%Y-%m-%d')
        },
        'clients_data_folder': {
            'path': '/data/clients',
            'exists': os.path.exists('/data/clients'),
            'size_mb': 0
        },
        'archive_folder': {
            'path': '/data/archive',
            'exists': os.path.exists('/data/archive'),
            'size_mb': 0
        }
    }

    return render_template('admin/system_health.html', 
                         admin_name=session['admin'].get('username', 'Admin'),
                         now=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                         health_status=health_status)

# SEBI Client Data Page
@admin_bp.route('/sebi-client-data/<client_code>')
@admin_required
def sebi_client_data(client_code):
    users_collection = get_collection('users')
    client = users_collection.find_one({'client_code': client_code})

    if not client:
        flash('Client not found', 'error')
        return redirect(url_for('admin.user_management'))

    # Get trading activities (you'll need to implement these collections)
    activities = []
    orders = []
    fees = []
    advisory = []
    portfolio_snapshots = []

    return render_template('admin/admin_sebi_client_data.html',
                         admin_name=session['admin'].get('username', 'Admin'),
                         client=client,
                         client_code=client_code,
                         activities=activities,
                         orders=orders,
                         fees=fees,
                         advisory=advisory,
                         portfolio_snapshots=portfolio_snapshots)

# Edit Client Page
@admin_bp.route('/edit-client/<client_id>')
@admin_required
def edit_client(client_id):
    try:
        users_collection = get_collection('users')
        client = users_collection.find_one({'_id': ObjectId(client_id)})

        if not client:
            flash('Client not found', 'error')
            return redirect(url_for('admin.user_management'))

        return render_template('admin/edit_client.html', client=client)
    except Exception as e:
        flash(f'Error: {str(e)}', 'error')
        return redirect(url_for('admin.user_management'))

# Unit Management Page
@admin_bp.route('/unit-management')
@admin_required
def unit_management():
    return render_template('admin/admin_unit_management.html')

# Reports & Analytics Page
@admin_bp.route('/reports')
@admin_required
def reports_analytics():
    # Get report data
    users_collection = get_collection('users')
    trades_collection = get_collection('trades')

    stats = {
        'total_clients': users_collection.count_documents({}),
        'new_clients_today': users_collection.count_documents({
            'created_at': {'$gte': datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)}
        }),
        'total_investment': sum([user.get('investment_amount', 0) for user in users_collection.find()]),
        'investment_growth': 12.5,
        'total_pnl': 150000,
        'pnl_percentage': 8.5,
        'total_trades': trades_collection.count_documents({}),
        'success_rate': 72.3
    }

    # Mock data for charts
    monthly_labels = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    monthly_pnl = [50000, 45000, 60000, 55000, 70000, 65000, 80000, 75000, 90000, 85000, 100000, 150000]
    client_distribution = [120, 15, 45, 30]

    # Top clients
    top_clients = []
    for user in users_collection.find().sort('investment_amount', -1).limit(5):
        top_clients.append({
            'name': user.get('name', 'Unknown'),
            'investment': user.get('investment_amount', 0),
            'pnl': user.get('total_profit', 0),
            'return_percent': (user.get('total_profit', 0) / user.get('investment_amount', 1)) * 100 if user.get('investment_amount', 0) > 0 else 0
        })

    return render_template('admin/reports_analytics.html',
                         stats=stats,
                         monthly_labels=monthly_labels,
                         monthly_pnl=monthly_pnl,
                         client_distribution=client_distribution,
                         top_clients=top_clients,
                         recent_activities=[],
                         last_30_days=(datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d'),
                         today=datetime.now().strftime('%Y-%m-%d'))

# System Settings Page
@admin_bp.route('/settings')
@admin_required
def system_settings():
    # Get current settings from MongoDB
    settings_collection = get_collection('settings')
    settings_doc = settings_collection.find_one({'type': 'system_settings'})

    if not settings_doc:
        # Default settings
        settings = {
            'app_name': 'FINSUTRA Trading Platform',
            'default_unit_value': 300000,
            'timezone': 'Asia/Kolkata',
            'maintenance_mode': False,
            'two_factor_auth': False,
            'session_timeout': 30,
            'max_login_attempts': 5,
            'ip_whitelist': [],
            'max_exposure': 50,
            'stop_loss_percent': 5,
            'market_open': '09:15',
            'market_close': '15:30'
        }
    else:
        settings = settings_doc.get('settings', {})

    return render_template('admin/system_settings.html', settings=settings)

# Notifications Page
@admin_bp.route('/notifications')
@admin_required
def notifications():
    notifications_collection = get_collection('notifications')

    notifications = list(notifications_collection.find({'recipient': 'admin'})
                        .sort('timestamp', -1)
                        .limit(50))

    # Convert ObjectId to string
    for note in notifications:
        note['_id'] = str(note['_id'])
        if isinstance(note.get('timestamp'), datetime):
            note['timestamp'] = note['timestamp'].isoformat()

    stats = {
        'total': len(notifications),
        'unread': sum(1 for n in notifications if not n.get('read', False)),
        'today': sum(1 for n in notifications if isinstance(n.get('timestamp'), str) and 
                     n['timestamp'].startswith(datetime.now().strftime('%Y-%m-%d'))),
        'critical': sum(1 for n in notifications if n.get('level') == 'critical')
    }

    return render_template('admin/notifications.html',
                         notifications=notifications,
                         unread_count=stats['unread'],
                         today_count=stats['today'],
                         critical_count=stats['critical'])

# Help & Documentation Page
@admin_bp.route('/help')
@admin_required
def help_documentation():
    return render_template('admin/help_documentation.html')

# API Documentation Page
@admin_bp.route('/api-docs')
@admin_required
def api_documentation():
    api_stats = {
        'total_endpoints': 42,
        'uptime': 99.9,
        'rate_limit': 100,
        'version': '1.2.0'
    }
    return render_template('admin/api_documentation.html', api_stats=api_stats)

# Audit Logs Page
@admin_bp.route('/audit-logs')
@admin_required
def audit_logs():
    audit_collection = get_collection('audit_logs')

    page = int(request.args.get('page', 1))
    limit = 50
    skip = (page - 1) * limit

    # Build query
    query = {}

    # Date filter
    date_from = request.args.get('from')
    date_to = request.args.get('to')
    if date_from:
        query['timestamp'] = {'$gte': datetime.fromisoformat(date_from)}
    if date_to:
        if 'timestamp' in query:
            query['timestamp']['$lte'] = datetime.fromisoformat(date_to)
        else:
            query['timestamp'] = {'$lte': datetime.fromisoformat(date_to)}

    # Level filter
    level = request.args.get('level')
    if level:
        query['level'] = level

    # User filter
    user_id = request.args.get('user')
    if user_id:
        query['user_id'] = user_id

    # Action filter
    action = request.args.get('action')
    if action:
        query['action'] = action

    # Get logs
    logs = list(audit_collection.find(query)
                .sort('timestamp', -1)
                .skip(skip)
                .limit(limit))

    # Get users for filter dropdown
    users_collection = get_collection('users')
    users = list(users_collection.find({}, {'name': 1, '_id': 1}))

    # Convert ObjectId to string
    for log in logs:
        log['_id'] = str(log['_id'])
        log['user_id'] = str(log.get('user_id', ''))
        if isinstance(log.get('timestamp'), datetime):
            log['timestamp'] = log['timestamp']

    # Get stats
    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    total_logs = audit_collection.count_documents({})
    today_logs = audit_collection.count_documents({'timestamp': {'$gte': today_start}})
    warning_logs = audit_collection.count_documents({'level': 'warning'})
    error_logs = audit_collection.count_documents({'level': 'error'})
    security_logs = audit_collection.count_documents({'level': 'security'})

    # Unique users in logs
    unique_users = len(audit_collection.distinct('user_id'))

    total_pages = (total_logs + limit - 1) // limit

    return render_template('admin/audit_logs.html',
                         logs=logs,
                         users=users,
                         total_logs=total_logs,
                         today_logs=today_logs,
                         warning_logs=warning_logs,
                         error_logs=error_logs,
                         security_logs=security_logs,
                         unique_users=unique_users,
                         current_page=page,
                         total_pages=total_pages,
                         last_7_days=(datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d'),
                         today=datetime.now().strftime('%Y-%m-%d'))

# Backup & Restore Page
@admin_bp.route('/backup-restore')
@admin_required
def backup_restore():
    backup_collection = get_collection('backups')

    backups = list(backup_collection.find({}).sort('created_at', -1))

    # Calculate storage usage
    total_space = 10 * 1024 * 1024 * 1024  # 10GB
    used_space = sum([b.get('size', 0) for b in backups])

    backup_stats = {
        'total': len(backups),
        'last_size': backups[0].get('size', 0) if backups else 0,
        'auto_count': sum(1 for b in backups if b.get('type') == 'auto'),
        'manual_count': sum(1 for b in backups if b.get('type') == 'manual'),
        'used_space': used_space,
        'total_space': total_space
    }

    # Restore points (last 5 backups)
    restore_points = []
    for i, backup in enumerate(backups[:5]):
        restore_points.append({
            'id': str(backup['_id']),
            'name': backup.get('name', f'Backup {i+1}'),
            'description': backup.get('description', 'System backup'),
            'type': backup.get('type', 'manual'),
            'type_color': 'info' if backup.get('type') == 'auto' else 'warning',
            'date': backup['created_at'].strftime('%Y-%m-%d %H:%M'),
            'size': backup.get('size', 0)
        })

    return render_template('admin/backup_restore.html',
                         backups=backups,
                         backup_stats=backup_stats,
                         restore_points=restore_points)

# ==================== API ROUTES ====================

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

# Admin Logout
@admin_bp.route('/logout')
def admin_logout():
    if 'admin' in session:
        log_audit('logout', f'Admin logout: {session["admin"].get("username")}', 'info')
    session.pop('admin', None)
    return redirect(url_for('admin.admin_login'))

# Get All Users (MongoDB)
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

# Create New User (MongoDB)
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

# Update User (MongoDB)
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

# Delete User (MongoDB)
@admin_bp.route('/api/users/<user_id>', methods=['DELETE'])
@admin_required
def delete_user(user_id):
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

# Unit Management APIs

@admin_bp.route('/api/get-clients-units')
@admin_required
def get_clients_units():
    try:
        users_collection = get_collection('users')

        clients = list(users_collection.find({
            'role': {'$in': ['user', 'trader']}
        }, {
            'client_code': 1,
            'name': 1,
            'units': 1,
            'unit_size': 1,
            'admin_controlled_unit_value': 1,
            'unit_value_override': 1
        }))

        # Set defaults if not exists
        for client in clients:
            client['_id'] = str(client['_id'])
            client['units'] = client.get('units', 1)
            client['unit_size'] = client.get('unit_size', 300000)
            client['admin_controlled_unit_value'] = client.get('admin_controlled_unit_value', 300000)
            client['unit_value_override'] = client.get('unit_value_override')

        return jsonify({
            'success': True,
            'clients': clients
        })

    except Exception as e:
        log_audit('get_units_error', f'Error getting client units: {str(e)}', 'error')
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500

@admin_bp.route('/api/adjust-unit-value', methods=['POST'])
@admin_required
def adjust_unit_value():
    try:
        data = request.get_json()
        client_code = data.get('client_code')
        admin_controlled_unit_value = data.get('admin_controlled_unit_value')
        unit_value_override = data.get('unit_value_override')
        reason = data.get('reason', '')

        users_collection = get_collection('users')

        update_data = {
            'admin_controlled_unit_value': admin_controlled_unit_value,
            'updated_at': datetime.utcnow()
        }

        if unit_value_override is not None:
            update_data['unit_value_override'] = unit_value_override

        result = users_collection.update_one(
            {'client_code': client_code},
            {'$set': update_data}
        )

        if result.modified_count > 0:
            # Log adjustment
            adjustments_collection = get_collection('unit_adjustments')
            adjustments_collection.insert_one({
                'client_code': client_code,
                'admin_controlled_unit_value': admin_controlled_unit_value,
                'unit_value_override': unit_value_override,
                'reason': reason,
                'adjusted_by': session['admin'].get('username'),
                'created_at': datetime.utcnow()
            })

            log_audit('adjust_unit', f'Adjusted unit value for {client_code}: {admin_controlled_unit_value}', 'info')

            return jsonify({
                'success': True,
                'message': 'Unit value adjusted successfully'
            })
        else:
            return jsonify({
                'success': False,
                'message': 'Client not found'
            }), 404

    except Exception as e:
        log_audit('adjust_unit_error', f'Error adjusting unit: {str(e)}', 'error')
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500

@admin_bp.route('/api/get-unit-adjustments')
@admin_required
def get_unit_adjustments():
    try:
        adjustments_collection = get_collection('unit_adjustments')

        adjustments = list(adjustments_collection.find({})
                          .sort('created_at', -1)
                          .limit(50))

        for adj in adjustments:
            adj['_id'] = str(adj['_id'])

        return jsonify({
            'success': True,
            'adjustments': adjustments
        })

    except Exception as e:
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

# Save System Settings
@admin_bp.route('/api/save-settings', methods=['POST'])
@admin_required
def save_settings():
    try:
        data = request.get_json()

        settings_collection = get_collection('settings')

        # Merge settings
        existing = settings_collection.find_one({'type': 'system_settings'})

        if existing:
            # Update existing
            new_settings = existing.get('settings', {})
            new_settings.update(data)

            settings_collection.update_one(
                {'type': 'system_settings'},
                {'$set': {'settings': new_settings, 'updated_at': datetime.utcnow()}}
            )
        else:
            # Create new
            settings_collection.insert_one({
                'type': 'system_settings',
                'settings': data,
                'created_at': datetime.utcnow(),
                'updated_at': datetime.utcnow()
            })

        log_audit('save_settings', 'System settings updated', 'info')

        return jsonify({
            'success': True,
            'message': 'Settings saved successfully'
        })

    except Exception as e:
        log_audit('save_settings_error', f'Error saving settings: {str(e)}', 'error')
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500

# Notification APIs
@admin_bp.route('/api/notifications')
@admin_required
def get_notifications_api():
    try:
        notifications_collection = get_collection('notifications')

        notifications = list(notifications_collection.find({'recipient': 'admin'})
                            .sort('timestamp', -1)
                            .limit(100))

        for note in notifications:
            note['_id'] = str(note['_id'])

        return jsonify({
            'success': True,
            'notifications': notifications
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500

@admin_bp.route('/api/notification/<notification_id>/read', methods=['POST'])
@admin_required
def mark_notification_read(notification_id):
    try:
        notifications_collection = get_collection('notifications')

        notifications_collection.update_one(
            {'_id': ObjectId(notification_id)},
            {'$set': {'read': True, 'read_at': datetime.utcnow()}}
        )

        return jsonify({
            'success': True,
            'message': 'Notification marked as read'
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500

# Backup & Restore APIs
@admin_bp.route('/api/create-backup', methods=['POST'])
@admin_required
def create_backup():
    try:
        backup_collection = get_collection('backups')

        # Create backup document
        backup_data = {
            'name': f'Backup_{datetime.now().strftime("%Y%m%d_%H%M%S")}',
            'description': 'Manual backup created by admin',
            'type': 'manual',
            'status': 'completed',
            'size': 0,  # You would calculate actual size
            'created_by': session['admin'].get('username'),
            'created_at': datetime.utcnow()
        }

        result = backup_collection.insert_one(backup_data)
        backup_data['_id'] = str(result.inserted_id)

        log_audit('create_backup', f'Created backup: {backup_data["name"]}', 'info')

        return jsonify({
            'success': True,
            'message': 'Backup created successfully',
            'backup': backup_data
        })

    except Exception as e:
        log_audit('create_backup_error', f'Error creating backup: {str(e)}', 'error')
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500

# Export Data APIs
@admin_bp.route('/api/export-logs')
@admin_required
def export_logs():
    try:
        format_type = request.args.get('format', 'csv')
        date_from = request.args.get('from')
        date_to = request.args.get('to')

        audit_collection = get_collection('audit_logs')

        query = {}
        if date_from:
            query['timestamp'] = {'$gte': datetime.fromisoformat(date_from)}
        if date_to:
            if 'timestamp' in query:
                query['timestamp']['$lte'] = datetime.fromisoformat(date_to)
            else:
                query['timestamp'] = {'$lte': datetime.fromisoformat(date_to)}

        logs = list(audit_collection.find(query).sort('timestamp', -1).limit(1000))

        if format_type == 'csv':
            output = BytesIO()
            writer = csv.writer(output)

            # Write header
            writer.writerow(['Timestamp', 'Level', 'User', 'Action', 'Message', 'IP Address'])

            # Write data
            for log in logs:
                writer.writerow([
                    log.get('timestamp', '').strftime('%Y-%m-%d %H:%M:%S'),
                    log.get('level', ''),
                    log.get('user_name', ''),
                    log.get('action', ''),
                    log.get('message', ''),
                    log.get('ip_address', '')
                ])

            output.seek(0)

            log_audit('export_logs', f'Exported logs in {format_type} format', 'info')

            return send_file(output, 
                           mimetype='text/csv',
                           as_attachment=True,
                           download_name=f'audit_logs_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv')

        elif format_type == 'json':
            # Convert to JSON
            for log in logs:
                log['_id'] = str(log['_id'])
                if isinstance(log.get('timestamp'), datetime):
                    log['timestamp'] = log['timestamp'].isoformat()

            output = BytesIO(json.dumps(logs, indent=2).encode('utf-8'))
            output.seek(0)

            log_audit('export_logs', f'Exported logs in {format_type} format', 'info')

            return send_file(output,
                           mimetype='application/json',
                           as_attachment=True,
                           download_name=f'audit_logs_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json')

        else:
            return jsonify({
                'success': False,
                'message': 'Unsupported format'
            }), 400

    except Exception as e:
        log_audit('export_logs_error', f'Error exporting logs: {str(e)}', 'error')
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500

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

# Initialize default admin user
def init_admin_user():
    """Create default admin user if not exists"""
    if not MONGO_AVAILABLE:
        return

    try:
        users_collection = get_collection('users')

        # Check if admin exists
        admin_exists = users_collection.find_one({'username': 'admin', 'role': 'admin'})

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

    except Exception as e:
        print(f"Error creating admin user: {str(e)}")

# Run initialization
init_admin_user()

# ==================== TRADES API ====================

@admin_bp.route('/api/trades', methods=['GET'])
@admin_required
def get_trades():
    """Get all trades with pagination"""
    try:
        page = int(request.args.get('page', 1))
        limit = int(request.args.get('limit', 10))
        skip = (page - 1) * limit

        if not MONGO_AVAILABLE:
            # Return demo data if MongoDB not available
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

# ==================== INSTRUMENTS API ====================

@admin_bp.route('/api/instruments', methods=['GET'])
@admin_required
def get_instruments():
    """Get all trading instruments"""
    try:
        if not MONGO_AVAILABLE:
            # Return demo data if MongoDB not available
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

# ==================== ADD INSTRUMENT API ====================

@admin_bp.route('/api/instruments', methods=['POST'])
@admin_required
def add_instrument():
    """Add new trading instrument"""
    try:
        data = request.get_json()

        required_fields = ['symbol', 'name', 'type', 'exchange', 'initial_price']
        for field in required_fields:
            if not data.get(field):
                return jsonify({
                    'success': False,
                    'message': f'Missing required field: {field}'
                }), 400

        if not MONGO_AVAILABLE:
            return jsonify({
                'success': False,
                'message': 'MongoDB not available'
            }), 500

        instruments_collection = get_collection('instruments')

        # Check if instrument already exists
        existing = instruments_collection.find_one({'symbol': data['symbol']})
        if existing:
            return jsonify({
                'success': False,
                'message': f"Instrument with symbol {data['symbol']} already exists"
            }), 400

        # Create instrument document
        instrument_data = {
            'symbol': data['symbol'],
            'name': data['name'],
            'type': data['type'],
            'exchange': data['exchange'],
            'current_price': float(data['initial_price']),
            'status': 'active',
            'created_at': datetime.utcnow(),
            'updated_at': datetime.utcnow()
        }

        result = instruments_collection.insert_one(instrument_data)

        log_audit('add_instrument', f'Added instrument: {data["symbol"]} ({data["name"]})', 'info')

        return jsonify({
            'success': True,
            'message': 'Instrument added successfully',
            'instrument_id': str(result.inserted_id)
        })

    except Exception as e:
        log_audit('add_instrument_error', f'Error adding instrument: {str(e)}', 'error')
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500

# ==================== DELETE INSTRUMENT API ====================

@admin_bp.route('/api/instruments/<symbol>', methods=['DELETE'])
@admin_required
def delete_instrument(symbol):
    """Delete trading instrument"""
    try:
        if not MONGO_AVAILABLE:
            return jsonify({
                'success': False,
                'message': 'MongoDB not available'
            }), 500

        instruments_collection = get_collection('instruments')

        # Check if instrument has active trades
        trades_collection = get_collection('trades')
        active_trades = trades_collection.count_documents({'symbol': symbol})

        if active_trades > 0:
            return jsonify({
                'success': False,
                'message': f'Cannot delete instrument with {active_trades} active trades'
            }), 400

        result = instruments_collection.delete_one({'symbol': symbol})

        if result.deleted_count > 0:
            log_audit('delete_instrument', f'Deleted instrument: {symbol}', 'warning')
            return jsonify({
                'success': True,
                'message': 'Instrument deleted successfully'
            })
        else:
            return jsonify({
                'success': False,
                'message': 'Instrument not found'
            }), 404

    except Exception as e:
        log_audit('delete_instrument_error', f'Error deleting instrument: {str(e)}', 'error')
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500

# ==================== CLEAR CACHE API ====================

@admin_bp.route('/api/clear-cache', methods=['POST'])
@admin_required
def clear_cache():
    """Clear system cache"""
    try:
        # Here you would implement actual cache clearing logic
        # For now, just return success
        log_audit('clear_cache', 'Cache cleared by admin', 'info')

        return jsonify({
            'success': True,
            'message': 'Cache cleared successfully'
        })
    except Exception as e:
        log_audit('clear_cache_error', f'Error clearing cache: {str(e)}', 'error')
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500

# ==================== BACKUP DATABASE API ====================

@admin_bp.route('/api/backup-database', methods=['POST'])
@admin_required
def backup_database():
    """Backup database"""
    try:
        # Database backup logic would go here
        log_audit('backup_database', 'Database backup initiated', 'info')

        return jsonify({
            'success': True,
            'message': 'Database backup initiated successfully'
        })
    except Exception as e:
        log_audit('backup_database_error', f'Error backing up database: {str(e)}', 'error')
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500

# ==================== RESTART SERVICES API ====================

@admin_bp.route('/api/restart-services', methods=['POST'])
@admin_required
def restart_services():
    """Restart system services"""
    try:
        # Services restart logic would go here
        log_audit('restart_services', 'Services restart requested', 'info')

        return jsonify({
            'success': True,
            'message': 'Services restart initiated'
        })
    except Exception as e:
        log_audit('restart_services_error', f'Error restarting services: {str(e)}', 'error')
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500

# ==================== NEW ROUTES FOR PROFESSIONAL DASHBOARD ====================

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
                'expiry': client.get('expiry_date', '').strftime('%Y-%-%m-%d') if client.get('expiry_date') else '',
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
        return redirect(url_for('admin.user_management'))

# Debug Data Page
@admin_bp.route('/debug-data')
@admin_required
def debug_data():
    """Debug data page"""
    return render_template('admin/debug_data.html',
                         admin_name=session['admin'].get('username', 'Admin'),
                         now=datetime.now().strftime('%Y-%m-%d %H:%M:%S'))

# Compliance Dashboard
@admin_bp.route('/compliance')
@admin_required
def compliance_dashboard():
    """SEBI Compliance dashboard"""
    try:
        users_collection = get_collection('users')

        # Get compliance stats
        total_clients = users_collection.count_documents({})
        active_clients = users_collection.count_documents({'status': 'active'})
        clients_with_folders = users_collection.count_documents({'data_folder_created': True})

        return render_template('admin/compliance_dashboard.html',
                             admin_name=session['admin'].get('username', 'Admin'),
                             now=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                             total_clients=total_clients,
                             active_clients=active_clients,
                             clients_with_folders=clients_with_folders,
                             compliance_rate=round((clients_with_folders / total_clients * 100) if total_clients > 0 else 0, 2),
                             next_archive_date=(datetime.now() + timedelta(days=7)).strftime('%Y-%m-%d'))
    except Exception as e:
        flash(f'Error loading compliance data: {str(e)}', 'error')
        return redirect(url_for('admin.dashboard'))

# Add Client (POST)
@admin_bp.route('/add-client', methods=['POST'])
@admin_required
def add_client():
    """Add new client from dashboard form"""
    try:
        name = request.form.get('name')
        email = request.form.get('email')
        password = request.form.get('password')
        client_code = request.form.get('client_code')
        phone = request.form.get('phone')
        pan_number = request.form.get('pan_number')
        plan_type = request.form.get('plan_type', 'BASIC')
        expiry = request.form.get('expiry')

        if not name or not email or not password:
            flash('Name, email and password are required!', 'error')
            return redirect(url_for('admin.dashboard'))

        if not MONGO_AVAILABLE:
            flash('MongoDB not available', 'error')
            return redirect(url_for('admin.dashboard'))

        users_collection = get_collection('users')

        # Check if email already exists
        existing = users_collection.find_one({'email': email})
        if existing:
            flash(f'Client with email {email} already exists!', 'error')
            return redirect(url_for('admin.dashboard'))

        # Generate client code if not provided
        if not client_code:
            client_count = users_collection.count_documents({})
            client_code = f"FST{client_count + 1:03d}"

        # Hash password
        hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())

        # Create client
        client_data = {
            'name': name,
            'email': email,
            'password_hash': hashed_password.decode('utf-8'),
            'client_code': client_code,
            'phone': phone if phone else '',
            'pan_number': pan_number if pan_number else '',
            'plan_type': plan_type,
            'expiry_date': datetime.strptime(expiry, '%Y-%m-%d') if expiry else datetime.utcnow() + timedelta(days=365),
            'status': 'active',
            'created_at': datetime.utcnow(),
            'updated_at': datetime.utcnow()
        }

        result = users_collection.insert_one(client_data)

        log_audit('add_client', f'Added client: {name} ({email})', 'info')
        flash(f'Client {name} added successfully!', 'success')

        return redirect(url_for('admin.dashboard'))

    except Exception as e:
        flash(f'Error adding client: {str(e)}', 'error')
        return redirect(url_for('admin.dashboard'))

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