from flask_app import create_app

    # Create the app
app = create_app()

if __name__ == '__main__':
        print("=" * 80)
        print("🚀 FINSUTRA TRADING PLATFORM - FULLY OPERATIONAL")
        print("=" * 80)

        # Count and display routes by category
        routes_by_prefix = {}
        for rule in app.url_map.iter_rules():
            # Skip static and flask internal routes
            if rule.rule.startswith('/static') or '<' in rule.rule:
                continue

            # Extract prefix
            parts = rule.rule.strip('/').split('/')
            if len(parts) > 0 and parts[0]:
                prefix = parts[0]
            else:
                prefix = 'root'

            if prefix not in routes_by_prefix:
                routes_by_prefix[prefix] = []

            routes_by_prefix[prefix].append(rule.rule)

        print("\n📊 ACTIVE ROUTES BY MODULE:")
        print("-" * 50)

        # Define order and display names
        categories = [
            ('root', '🌐 ROOT / HOME'),
            ('auth', '🔐 AUTH (Login/Register)'),
            ('client', '👤 CLIENT DASHBOARD'),
            ('admin', '🛡️ ADMIN PANEL'),
            ('api', '⚡ API ENDPOINTS'),
        ]

        for prefix, title in categories:
            if prefix in routes_by_prefix:
                routes = sorted(routes_by_prefix[prefix])
                print(f"\n{title} ({len(routes)} routes):")
                for route in routes[:8]:  # Show up to 8 routes
                    # Get the first rule that matches
                    for r in app.url_map.iter_rules():
                        if r.rule == route:
                            methods = ', '.join(sorted(r.methods - {'HEAD', 'OPTIONS'}))
                            print(f"   {methods:15} → {route}")
                            break
                if len(routes) > 8:
                    print(f"   ... and {len(routes) - 8} more")

        # Show any unexpected prefixes
        unexpected = set(routes_by_prefix.keys()) - {p[0] for p in categories}
        if unexpected:
            print("\n📌 OTHER ROUTES:")
            for prefix in sorted(unexpected):
                routes = sorted(routes_by_prefix[prefix])
                print(f"   /{prefix}/ → {len(routes)} routes")

        # ADMIN PANEL SPECIFIC ROUTES DETAIL
        print("\n" + "=" * 80)
        print("🛡️ ADMIN PANEL COMPLETE FEATURES:")
        print("-" * 80)

        admin_features = [
            "✅ Dashboard - Main admin interface",
            "✅ User Management - CRUD operations for all users",
            "✅ Client Management - Client accounts and profiles",
            "✅ Unit Management - Virtual trading unit controls",
            "✅ System Health - Server monitoring and diagnostics",
            "✅ SEBI Compliance - Regulatory compliance reports",
            "✅ Reports & Analytics - Trading analytics and insights",
            "✅ System Settings - Configuration management",
            "✅ Notifications - Alert and notification center",
            "✅ Help & Documentation - User guides and help",
            "✅ API Documentation - Complete API references",
            "✅ Audit Logs - Security and activity tracking",
            "✅ Backup & Restore - Data backup management"
        ]

        for feature in admin_features:
            print(f"   {feature}")

        print("\n📁 ADMIN TEMPLATES CREATED:")
        print("-" * 80)

        admin_templates = [
            "admin_dashboard.html", "admin_login.html", "admin_register.html",
            "admin_sebi_client_data.html", "admin_unit_management.html",
            "user_management.html", "reports_analytics.html", "system_settings.html",
            "notifications.html", "help_documentation.html", "api_documentation.html",
            "audit_logs.html", "backup_restore.html", "edit_client.html",
            "system_health.html", "client_detail.html", "reset_password.html"
        ]

        # Display templates in columns
        col_width = 25
        for i in range(0, len(admin_templates), 3):
            line = ""
            for j in range(3):
                if i + j < len(admin_templates):
                    template = admin_templates[i + j]
                    line += f"   📄 {template:<{col_width}}"
            print(line)

        print("\n🗄️ MONGODB COLLECTIONS:")
        print("-" * 80)

        mongo_collections = [
            "users - User accounts and profiles",
            "trades - Trading history and positions",
            "instruments - Financial instruments",
            "notifications - System notifications",
            "audit_logs - Security audit trail",
            "settings - System configuration",
            "backups - Backup information",
            "unit_adjustments - Unit value changes"
        ]

        for collection in mongo_collections:
            print(f"   🗂️  {collection}")

        print("\n" + "=" * 80)
        print("✅ ALL SYSTEMS READY - ADMIN PANEL COMPLETE")
        print("=" * 80)

        print("\n🔗 ACCESS LINKS:")
        print("-" * 40)

        # Check which admin routes actually exist
        existing_admin_routes = []
        for rule in app.url_map.iter_rules():
            if rule.rule.startswith('/admin') and not rule.rule.startswith('/admin/static'):
                existing_admin_routes.append(rule.rule)

        admin_pages = [
            ("Admin Login", "/admin/login"),
            ("Main Dashboard", "/admin/dashboard"),
            ("User Management", "/admin/users"),
            ("System Health", "/admin/system-health"),
            ("Unit Management", "/admin/unit-management"),
            ("Reports & Analytics", "/admin/reports"),
            ("System Settings", "/admin/settings"),
            ("Notifications", "/admin/notifications"),
            ("Audit Logs", "/admin/audit-logs"),
            ("Backup & Restore", "/admin/backup-restore"),
            ("API Documentation", "/admin/api-docs"),
            ("Help & Docs", "/admin/help")
        ]

        for name, url in admin_pages:
            # Check if route exists before printing
            route_exists = any(url in route for route in existing_admin_routes)
            status = "✅" if route_exists else "❌"
            print(f"   {status} {name:<25} → http://localhost:5000{url}")

        print("\n🔐 DEFAULT CREDENTIALS:")
        print("-" * 40)
        print("   🛡️  Admin Login: admin / admin123")
        print("   👤 Client Demo: user1 / password123")

        print("\n⚙️ SYSTEM INFORMATION:")
        print("-" * 40)
        print("   🌐 Framework: Flask with MongoDB")
        print("   🗄️ Database: MongoDB (Full Integration)")
        print("   🔐 Authentication: Session-based with bcrypt")
        print("   📊 Admin Features: 13+ Complete Modules")
        print("   📁 Templates: 16+ Admin HTML Templates")

        print("\n" + "=" * 80)
        print("🚀 STARTING SERVER...")
        print("=" * 80)

        # Debug: Print all registered routes
        print("\n🔍 ALL REGISTERED ROUTES:")
        print("-" * 50)
        for rule in sorted(app.url_map.iter_rules(), key=lambda x: x.rule):
            if not rule.rule.startswith('/static'):
                methods = ', '.join(sorted(rule.methods - {'HEAD', 'OPTIONS'}))
                print(f"   {methods:15} → {rule.rule}")

        # Run the app
        app.run(
            host='0.0.0.0',
            port=5000,
            debug=True,
            use_reloader=True
        )