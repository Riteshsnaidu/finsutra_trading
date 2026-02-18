# test_positions.py - Yeh file run karke dekho kya output aata hai

from flask import Flask, jsonify, session
from flask_app.routes.client_routes import client_bp  # Yeh important hai
from flask_app import create_app  # Agar aapka main app create_app() se banta hai

app = create_app()  # Ya agar direct app.py mein app = Flask(__name__) hai to woh use karo

# Test route - direct browser mein kholo
@app.route('/test-positions')
def test_positions():
    with app.app_context():
        print("\n" + "="*60)
        print("🔍 TEST POSITIONS STARTED")
        print("="*60)

        # 1. Check karo session mein client_id hai ya nahi
        client_id = session.get('client_id')
        print(f"1. Session client_id: {client_id}")

        if not client_id:
            return "<h1>❌ ERROR: Login nahi ho! Pehle login karo.</h1>"

        # 2. Engine ko call karo (exact same code jo API mein hai)
        try:
            from flask_app.routes.client_routes import get_client_engine
            engine = get_client_engine(client_id)
            print(f"2. Engine mila? {engine is not None}")

            if engine and hasattr(engine, 'clients') and client_id in engine.clients:
                client_engine = engine.clients[client_id]
                position_open = client_engine.state.get("position_open", False)
                print(f"3. Position open hai? {position_open}")
                print(f"4. Units: {client_engine.units}")
                print(f"5. State keys: {list(client_engine.state.keys())}")

                if position_open:
                    print("✅ REAL DATA FROM ENGINE:")
                    print(f"   CE Strike: {client_engine.state.get('buy_ce_strike')}")
                    print(f"   PE Strike: {client_engine.state.get('buy_pe_strike')}")
                    print(f"   CE Entry: {client_engine.state.get('ce_entry_price')}")
                    print(f"   Current CE: {client_engine.state.get('current_ce_price')}")
                else:
                    print("⚠️ Position open nahi hai engine mein")
            else:
                print("❌ Engine mein client nahi mila ya engine None hai")

        except Exception as e:
            print(f"❌ EXCEPTION: {e}")
            import traceback
            traceback.print_exc()

        print("="*60)

        # Browser mein simple output
        return f"""
        <h1>🔍 TEST POSITIONS RESULT</h1>
        <pre>
Client ID: {client_id}
Engine Available: {engine is not None if 'engine' in locals() else 'Error'}
Position Open: {position_open if 'position_open' in locals() else 'N/A'}
        </pre>
        <p><a href="/client/virtual_dashboard">← Back to Dashboard</a></p>
        <p>Terminal mein full logs dekho!</p>
        """

if __name__ == '__main__':
    print("🚀 Test file chal rahi hai...")
    print("Browser mein jao: http://127.0.0.1:5000/test-positions  (ya Replit preview mein)")
    app.run(debug=True)