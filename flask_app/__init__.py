from flask import Flask, render_template, redirect, url_for
from flask_cors import CORS
import os
from datetime import timedelta
from pathlib import Path
from flask_app.extensions import mongo
from flask_mail import Mail

mail = Mail()  # Flask-Mail instance

def create_app():
    base_dir = Path(__file__).parent.parent
    templates_path = base_dir / "flask_app" / "templates"

    app = Flask(
        __name__,
        template_folder=str(templates_path),
        static_folder="static"
    )

    # ====================== APP CONFIG ======================
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "finsutra-secret-2025-12345-admin-panel")
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=7)
    app.config["SESSION_COOKIE_NAME"] = "finsutra_admin_session"
    app.config["SESSION_COOKIE_SECURE"] = False
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["JSON_SORT_KEYS"] = False

    # ====================== MONGO CONFIG ======================
    app.config["MONGO_URI"] = os.getenv("MONGO_URI", "mongodb://localhost:27017/finsutra")
    mongo.init_app(app)
    print("✅ MongoDB initialized")

    # ====================== MAIL CONFIG ======================
    app.config["MAIL_SERVER"] = os.getenv("MAIL_SERVER", "smtp.gmail.com")
    app.config["MAIL_PORT"] = int(os.getenv("MAIL_PORT", 587))
    app.config["MAIL_USE_TLS"] = os.getenv("MAIL_USE_TLS", "True") == "True"
    app.config["MAIL_USE_SSL"] = os.getenv("MAIL_USE_SSL", "False") == "True"
    app.config["MAIL_USERNAME"] = os.getenv("EMAIL_SENDER")
    app.config["MAIL_PASSWORD"] = os.getenv("EMAIL_PASSWORD")
    app.config["APP_URL"] = os.getenv("APP_URL", f"http://localhost:5000")

    mail.init_app(app)
    print("✅ Flask-Mail initialized")

    # ====================== CORS ======================
    CORS(app, supports_credentials=True)

    print("\n" + "=" * 80)
    print("🚀 INITIALIZING FINSUTRA ADMIN PANEL")
    print("=" * 80)

    # ====================== BLUEPRINTS ======================
    try:
        from flask_app.routes.admin_routes import admin_bp
        app.register_blueprint(admin_bp, url_prefix='/admin')
        print("✅ Admin blueprint registered")
    except ImportError as e:
        print(f"❌ Error importing admin routes: {e}")

    try:
        from flask_app.routes.auth_routes import auth_bp
        app.register_blueprint(auth_bp, url_prefix='/auth')
        print("✅ Auth blueprint registered")
    except ImportError as e:
        print(f"⚠️ Auth routes not available: {e}")

    try:
        from flask_app.routes.client_routes import client_bp
        app.register_blueprint(client_bp, url_prefix='/client')
        print("✅ Client blueprint registered")
    except ImportError as e:
        print(f"⚠️ Client routes not available: {e}")

    # ====================== ROUTES ======================
    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route('/admin')
    def admin_redirect():
        return redirect(url_for('admin.admin_login'))

    @app.route('/health')
    def health_check():
        return {'status': 'healthy', 'service': 'finsutra-admin'}, 200

    # ====================== ERROR HANDLERS ======================
    @app.errorhandler(404)
    def not_found(error):
        return render_template('errors/404.html'), 404

    @app.errorhandler(500)
    def internal_error(error):
        return render_template('errors/500.html'), 500

    print("✅ Application initialization complete")
    return app
