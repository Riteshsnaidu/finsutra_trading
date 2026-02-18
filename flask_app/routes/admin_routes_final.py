from flask import Blueprint, render_template, request, session, redirect
from datetime import datetime, timedelta

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')

@admin_bp.route('/login', methods=['GET', 'POST'])
def admin_login():
    """Admin login page - handles both GET and POST"""
    
    if request.method == 'POST':
        admin_id = request.form.get('admin_id', '').strip()
        password = request.form.get('password', '').strip()
        
        print(f"🔒 Admin login attempt: {admin_id}")
        
        if admin_id == 'admin' and password == 'admin123':
            session['admin'] = True
            session['admin_user'] = admin_id
            print("✅ Admin login successful")
            return redirect('/admin/dashboard')
        else:
            print("❌ Admin login failed")
            return redirect('/admin/login?error=1')
    
    print("🔒 Admin login page accessed")
    error = request.args.get('error')
    
    try:
        return render_template('admin/admin_login.html', error=error)
    except Exception as e:
        print(f"Template error: {e}")
        return f'''
        <!DOCTYPE html>
        <html>
        <head><title>Admin Login</title></head>
        <body>
            <h1>Admin Login</h1>
            {"<p style='color:red'>Invalid credentials</p>" if error == '1' else ''}
            <form method="POST">
                <input name="admin_id" placeholder="Admin ID"><br>
                <input type="password" name="password" placeholder="Password"><br>
                <button>Login</button>
            </form>
        </body>
        </html>
        '''

@admin_bp.route('/dashboard')
def admin_dashboard():
    """Admin dashboard"""
    if 'admin' not in session:
        return redirect('/admin/login')
    
    try:
        # Sample data for the template
        return render_template('admin/admin_dashboard.html',
                            username=session.get('admin_user', 'Admin'),
                            total_clients=25,
                            active_clients=18,
                            total_investment=3850000,
                            total_profit=525000,
                            compliance_stats={'next_archive': '2025-12-31'},
                            now=datetime.now(),
                            timedelta=timedelta)  # Pass timedelta to template
    except Exception as e:
        print(f"Dashboard error: {e}")
        return f'''
        <!DOCTYPE html>
        <html>
        <head><title>Admin Dashboard</title></head>
        <body>
            <h1>Admin Dashboard</h1>
            <p>Welcome, {session.get('admin_user', 'Admin')}!</p>
            <p><strong>Quick Stats:</strong></p>
            <ul>
                <li>Total Clients: 25</li>
                <li>Active Clients: 18</li>
                <li>Total Investment: ₹38.5L</li>
                <li>Total Profit: ₹5.25L</li>
            </ul>
            <p><a href="/admin/logout">Logout</a> | <a href="/">Home</a></p>
        </body>
        </html>
        '''

@admin_bp.route('/logout')
def admin_logout():
    """Admin logout"""
    session.pop('admin', None)
    session.pop('admin_user', None)
    return redirect('/')
