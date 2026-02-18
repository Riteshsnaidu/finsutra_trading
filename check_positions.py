#!/usr/bin/env python3
"""
FINSUTRA POSITIONS CHECK SCRIPT
Run this to check ALL positions for a client
"""

import json
import sys
import os
from pathlib import Path
from datetime import datetime
import pymongo
from pymongo import MongoClient

# Add project root to path
project_root = Path("/home/runner/workspace/finsutra_trading")
sys.path.insert(0, str(project_root))

def check_mongodb_positions(client_id=None, client_code=None, email=None):
    """Check positions in MongoDB"""
    print("\n" + "="*70)
    print("🔍 CHECKING MONGODB POSITIONS")
    print("="*70)

    try:
        # Try to connect to MongoDB
        mongo_uri = os.environ.get('MONGO_URI', 'mongodb://localhost:27017/finsutra_trading')
        client = MongoClient(mongo_uri, serverSelectionTimeoutMS=5000)

        # Test connection
        client.admin.command('ping')
        print("✅ MongoDB Connected")

        db = client.get_database()
        print(f"📊 Database: {db.name}")

        # List all collections
        collections = db.list_collection_names()
        print(f"📁 Collections: {collections}")

        # Check positions collection
        if 'positions' in collections:
            print("\n📍 POSITIONS COLLECTION FOUND")

            # Build query
            query = {}
            if client_id:
                query['client_id'] = client_id
            if client_code:
                query['client_code'] = client_code
            if email:
                query['email'] = email

            if not query:
                query = {}  # Show all if no filter

            positions = list(db.positions.find(query))

            print(f"📈 Total positions in DB: {len(positions)}")

            # Categorize by status
            open_positions = [p for p in positions if p.get('status') in ['open', 'active']]
            closed_positions = [p for p in positions if p.get('status') in ['closed', 'expired']]

            print(f"   🟢 Open positions: {len(open_positions)}")
            print(f"   🔴 Closed positions: {len(closed_positions)}")

            # Show open positions details
            if open_positions:
                print("\n📋 OPEN POSITIONS DETAILS:")
                for i, pos in enumerate(open_positions[:5]):  # Show first 5
                    print(f"\n   Position {i+1}:")
                    print(f"     Symbol: {pos.get('symbol', 'N/A')}")
                    print(f"     Action: {pos.get('action', 'N/A')}")
                    print(f"     Strike: {pos.get('strike', 'N/A')}")
                    print(f"     Option: {pos.get('option_type', 'N/A')}")
                    print(f"     Qty: {pos.get('quantity', 'N/A')}")
                    print(f"     Entry: ₹{pos.get('entry_price', 'N/A')}")
                    print(f"     Current: ₹{pos.get('current_price', 'N/A')}")
                    print(f"     P&L: ₹{pos.get('pnl', 'N/A')}")
                    print(f"     Status: {pos.get('status', 'N/A')}")
                    print(f"     Entry Time: {pos.get('entry_time', 'N/A')}")
                    print(f"     Client ID: {pos.get('client_id', 'N/A')}")

            # Show closed positions summary
            if closed_positions:
                print(f"\n📋 Last 3 CLOSED POSITIONS:")
                for pos in closed_positions[-3:]:
                    print(f"   - {pos.get('symbol', 'N/A')} {pos.get('strike', 'N/A')}{pos.get('option_type', 'N/A')} | "
                          f"Exit: {pos.get('exit_time', 'N/A')} | Reason: {pos.get('exit_reason', 'N/A')}")

        else:
            print("❌ 'positions' collection NOT FOUND in MongoDB")
            print("   Creating sample positions for testing...")

            # Create sample positions if collection doesn't exist
            if client_id:
                sample_position = {
                    'client_id': client_id,
                    'client_code': client_code or f"TEST-{client_id[:8]}",
                    'symbol': 'NIFTY',
                    'strike': 22100,
                    'action': 'BUY',
                    'option_type': 'CE',
                    'quantity': 50,
                    'entry_price': 120.50,
                    'current_price': 125.75,
                    'pnl': 262.50,
                    'status': 'open',
                    'entry_time': datetime.utcnow(),
                    'source': 'check_script_sample'
                }

                db.positions.insert_one(sample_position)
                print("✅ Created sample position for testing")

        # Check clients collection
        if 'clients' in collections:
            print("\n📍 CLIENTS COLLECTION:")
            clients = list(db.clients.find({}))
            print(f"   Total clients: {len(clients)}")

            # Show client details if client_id provided
            if client_id:
                client_doc = db.clients.find_one({'client_id': client_id})
                if client_doc:
                    print(f"\n   👤 Client Found:")
                    print(f"      Name: {client_doc.get('name', 'N/A')}")
                    print(f"      Email: {client_doc.get('email', 'N/A')}")
                    print(f"      Client Code: {client_doc.get('client_code', 'N/A')}")
                    print(f"      Bot Active: {client_doc.get('bot_active', False)}")
                    print(f"      Trading Units: {client_doc.get('trading_units', 'N/A')}")

        client.close()

    except Exception as e:
        print(f"❌ MongoDB Error: {e}")
        return False

    return True

def check_file_positions(client_id):
    """Check positions in client files"""
    print("\n" + "="*70)
    print("📁 CHECKING CLIENT FILES")
    print("="*70)

    client_dir = project_root / "clients" / client_id

    if not client_dir.exists():
        print(f"❌ Client directory not found: {client_dir}")
        return False

    print(f"✅ Client directory found: {client_dir}")

    # Check config.json
    config_path = client_dir / "config.json"
    if config_path.exists():
        try:
            with open(config_path, 'r') as f:
                config = json.load(f)
            print(f"\n📄 config.json:")
            print(f"   Client Code: {config.get('client_code', 'N/A')}")
            print(f"   Name: {config.get('name', 'N/A')}")
            print(f"   Bot Active: {config.get('bot_active', False)}")
            print(f"   Units: {config.get('units', 'N/A')}")
        except Exception as e:
            print(f"❌ Error reading config.json: {e}")
    else:
        print("❌ config.json not found")

    # Check state.json
    state_path = client_dir / "state.json"
    if state_path.exists():
        try:
            with open(state_path, 'r') as f:
                state = json.load(f)
            print(f"\n📊 state.json:")
            print(f"   Position Open: {state.get('position_open', False)}")
            print(f"   Current MTM: ₹{state.get('current_mtm', 0)}")
            print(f"   Entry Nifty: ₹{state.get('entry_nifty', 0)}")
            print(f"   Buy CE Strike: {state.get('buy_ce_strike', 'N/A')}")
            print(f"   Buy PE Strike: {state.get('buy_pe_strike', 'N/A')}")
            print(f"   Last Action: {state.get('last_action', 'N/A')}")

            # Check if it's a 4-leg position
            if all(k in state for k in ['buy_ce_strike', 'buy_pe_strike', 'short_ce_strike', 'short_pe_strike']):
                print(f"\n   🔄 4-LEG POSITION DETECTED:")
                print(f"      Buy CE: {state.get('buy_ce_strike')}")
                print(f"      Buy PE: {state.get('buy_pe_strike')}")
                print(f"      Short CE: {state.get('short_ce_strike')}")
                print(f"      Short PE: {state.get('short_pe_strike')}")

        except Exception as e:
            print(f"❌ Error reading state.json: {e}")
    else:
        print("❌ state.json not found")

    # Check trades directory
    trades_dir = project_root / "trades" / client_id
    if trades_dir.exists():
        trade_files = list(trades_dir.glob("*.json"))
        print(f"\n💼 Trades directory: {len(trade_files)} files")
        if trade_files:
            # Show latest trade file
            latest_trade = max(trade_files, key=lambda x: x.stat().st_mtime)
            try:
                with open(latest_trade, 'r') as f:
                    trade_data = json.load(f)
                print(f"   Latest trade: {latest_trade.name}")
                print(f"   Trade details: {trade_data.get('action', 'N/A')} {trade_data.get('quantity', 'N/A')} lots")
            except:
                pass

    return True

def check_engine_positions(client_id):
    """Check if trading engine has positions"""
    print("\n" + "="*70)
    print("🤖 CHECKING TRADING ENGINE")
    print("="*70)

    try:
        # Try to import engine
        engine_path = project_root / "trading_engine"
        if engine_path.exists():
            sys.path.insert(0, str(engine_path))

            try:
                from engine_manager import get_or_create_engine

                print("✅ Engine module found")
                engine = get_or_create_engine()

                if engine and hasattr(engine, 'clients'):
                    if client_id in engine.clients:
                        client_engine = engine.clients[client_id]
                        print(f"\n   🚀 Engine client found: {client_id}")
                        print(f"      Bot Active: {getattr(client_engine, 'bot_active', False)}")

                        if hasattr(client_engine, 'state'):
                            state = client_engine.state
                            print(f"      Position Open: {state.get('position_open', False)}")
                            print(f"      Current MTM: ₹{state.get('current_mtm', 0)}")

                            if state.get('position_open', False):
                                print(f"\n      📈 ENGINE POSITION DETAILS:")
                                print(f"         Entry Price: ₹{state.get('entry_nifty', 0)}")
                                print(f"         Buy CE Strike: {state.get('buy_ce_strike', 'N/A')}")
                                print(f"         Buy PE Strike: {state.get('buy_pe_strike', 'N/A')}")
                                print(f"         Units: {getattr(client_engine, 'units', 'N/A')}")
                    else:
                        print(f"   ⚠️ Client not found in engine: {client_id}")
                else:
                    print("   ⚠️ Engine clients not available")

            except ImportError as e:
                print(f"   ⚠️ Could not import engine: {e}")
            except Exception as e:
                print(f"   ⚠️ Engine error: {e}")
        else:
            print("❌ Trading engine directory not found")

    except Exception as e:
        print(f"❌ Engine check error: {e}")

    return True

def create_test_position(client_id, client_code):
    """Create a test position for debugging"""
    print("\n" + "="*70)
    print("🧪 CREATING TEST POSITION")
    print("="*70)

    try:
        mongo_uri = os.environ.get('MONGO_URI', 'mongodb://localhost:27017/finsutra_trading')
        client = MongoClient(mongo_uri)
        db = client.get_database()

        # Create positions collection if not exists
        if 'positions' not in db.list_collection_names():
            db.create_collection('positions')

        test_position = {
            'client_id': client_id,
            'client_code': client_code,
            'symbol': 'NIFTY',
            'strike': 22100,
            'action': 'BUY',
            'option_type': 'CE',
            'quantity': 50,
            'entry_price': 120.50,
            'current_price': 125.75,
            'pnl': 262.50,
            'status': 'open',
            'entry_time': datetime.utcnow(),
            'created_by': 'debug_script'
        }

        result = db.positions.insert_one(test_position)
        print(f"✅ Test position created with ID: {result.inserted_id}")
        print(f"   Symbol: NIFTY22100CE")
        print(f"   Quantity: 50")
        print(f"   P&L: ₹262.50")

        client.close()
        return True

    except Exception as e:
        print(f"❌ Error creating test position: {e}")
        return False

def main():
    """Main function"""
    print("\n" + "="*70)
    print("🚀 FINSUTRA POSITIONS CHECK SCRIPT")
    print("="*70)

    # Get client info
    client_id = input("Enter Client ID (or press Enter for default): ").strip()
    client_code = input("Enter Client Code (optional): ").strip()
    email = input("Enter Email (optional): ").strip()

    if not client_id:
        # Try to get from environment or use default
        client_id = os.environ.get('DEFAULT_CLIENT_ID', 'test_client')
        print(f"⚠️ Using default client ID: {client_id}")

    print(f"\n🔍 Checking positions for:")
    print(f"   Client ID: {client_id}")
    print(f"   Client Code: {client_code or 'Not specified'}")
    print(f"   Email: {email or 'Not specified'}")

    # Run all checks
    check_mongodb_positions(client_id, client_code, email)
    check_file_positions(client_id)
    check_engine_positions(client_id)

    # Ask if user wants to create test position
    print("\n" + "="*70)
    create_test = input("\nCreate test position? (y/n): ").strip().lower()
    if create_test == 'y':
        if not client_code:
            client_code = input("Enter client code for test position: ").strip()
        create_test_position(client_id, client_code or f"TEST-{client_id[:8]}")

    print("\n" + "="*70)
    print("✅ CHECK COMPLETE")
    print("="*70)

    # Recommendations
    print("\n🎯 RECOMMENDATIONS:")
    print("1. If no positions found, check if bot is actually running")
    print("2. Check trading engine logs for position entries")
    print("3. Verify MongoDB connection is working")
    print("4. Check client's state.json for position data")

    # Next steps
    print("\n🔧 NEXT STEPS TO FIX DASHBOARD:")
    print("1. Run: python check_positions.py")
    print("2. Check the output above")
    print("3. If positions exist but not showing, check API endpoint")
    print("4. If no positions, check bot logs")

if __name__ == "__main__":
    main()