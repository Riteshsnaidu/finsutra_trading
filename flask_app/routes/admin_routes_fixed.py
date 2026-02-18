from flask import Blueprint, render_template, request, session, redirect, url_for

# Use admin_bp to match the import in __init__.py
admin_bp = Blueprint('admin', __name__, url_prefix='/admin')

@admin_bp.route('/login', methods=['GET'])
def admin_login():
    """Admin login page"""
    print("Admin login page accessed")
    try:
        return render_template('admin/admin_login.html')
    except Exception as e:
        print(f"Admin template error: {e}")
        return '''
        <!DOCTYPE html>
        <html>
        <head>
            <title>Admin Login - Finsutra</title>
            <style>
                body { font-family: Arial; max-width: 400px; margin: 50px auto; padding: 20px; background: #f8f9fa; }
                .login-box { background: white; padding: 30px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }
                h1 { color: #dc3545; margin-bottom: 20px; text-align: center; }
                input { width: 100%; padding: 12px; margin: 10px 0; border: 1px solid #ddd; border-radius: 5px; }
                button { background: #dc3545; color: white; padding: 12px; border: none; border-radius: 5px; cursor: pointer; width: 100%; }
                .error { color: #dc3545; text-align: center; margin: 10px 0; }
            </style>
        </head>
        <body>
            <div class="login-box">
                <h1>🔒 Admin Portal</h1>
                <form method="POST" action="/admin/login-process">
                    <input name="admin_id" placeholder="Admin ID" required>
                    <input type="password" name="password" placeholder="Password" required>
                    <button type="submit">Login as Admin</button>
                </form>
                <p style="text-align: center; margin-top: 15px;">
                    <a href="/">← Back to Main Site</a>
                </p>
            </div>
        </body>
        </html>
        '''

@admin_bp.route('/login-process', methods=['POST'])
def admin_login_process():
    """Process admin login"""
    admin_id = request.form.get('admin_id', '').strip()
    password = request.form.get('password', '').strip()
    
    print(f"Admin login attempt: {admin_id}")
    
    if admin_id == 'admin' and password == 'admin123':
        session['admin'] = True
        session['admin_user'] = admin_id
        return redirect('/admin/dashboard')
    else:
        return redirect('/admin/login?error=1')

@admin_bp.route('/dashboard')
def admin_dashboard():
    """Admin dashboard"""
    if 'admin' not in session:
        return redirect('/admin/login')
    
    try:
        return render_template('admin/admin_dashboard.html')
    except:
        return f'''
        <!DOCTYPE html>
        <html>
        <head><title>Admin Dashboard</title></head>
        <body>
            <h1>Admin Dashboard</h1>
            <p>Welcome, {session.get('admin_user', 'Admin')}!</p>
            <ul>
                <li><a href="/admin/clients">Manage Clients</a></li>
                <li><a href="/admin/system">System Health</a></li>
                <li><a href="/admin/bots">Trading Bots</a></li>
                <li><a href="/admin/settings">Settings</a></li>
            </ul>
            <p><a href="/auth/logout">Logout</a></p>
        </body>
        </html>
        '''

@admin_bp.route('/clients')
def admin_clients():
    """Manage clients"""
    if 'admin' not in session:
        return redirect('/admin/login')
    
    return '''
    <!DOCTYPE html>
    <html>
    <head><title>Manage Clients</title></head>
<body>
        <h1>Client Management</h1>
        <p>Client management page</p>
        <p><a href="/admin/dashboard">← Back to Dashboard</a></p>
    </body>
    </html>
    '''

@admin_bp.route('/logout')
def admin_logout():
    """Admin logout"""
    session.pop('admin', None)
    session.pop('admin_user', None)
    return redirect('/')
