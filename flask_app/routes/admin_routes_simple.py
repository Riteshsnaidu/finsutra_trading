from flask import Blueprint, render_template, request, session, redirect

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')

# Route 1: Show login form (GET)
@admin_bp.route('/login', methods=['GET'])
def show_login():
    return '''
    <!DOCTYPE html>
    <html>
    <head><title>Admin Login</title></head>
    <body>
        <h1>Admin Login</h1>
        <form method="POST" action="/admin/login-post">
            <input name="admin_id" placeholder="Admin ID"><br>
            <input type="password" name="password" placeholder="Password"><br>
            <button>Login</button>
        </form>
    </body>
    </html>
    '''

# Route 2: Process login (POST) - SEPARATE ROUTE
@admin_bp.route('/login-post', methods=['POST'])
def process_login():
    admin_id = request.form.get('admin_id', '')
    password = request.form.get('password', '')
    
    if admin_id == 'admin' and password == 'admin123':
        session['admin'] = True
        return redirect('/admin/dashboard')
    
    return redirect('/admin/login?error=1')

# Route 3: Dashboard
@admin_bp.route('/dashboard')
def dashboard():
    if 'admin' not in session:
        return redirect('/admin/login')
    
    return '''
    <!DOCTYPE html>
    <html>
    <head><title>Admin Dashboard</title></head>
    <body>
        <h1>Admin Dashboard</h1>
        <p>Welcome, Admin!</p>
        <p><a href="/">Home</a> | <a href="/admin/logout">Logout</a></p>
    </body>
    </html>
    '''

# Route 4: Logout
@admin_bp.route('/logout')
def logout():
    session.pop('admin', None)
    return redirect('/')
