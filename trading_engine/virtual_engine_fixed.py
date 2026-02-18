#!/usr/bin/env python3
"""
VIRTUAL ENGINE - FINAL WORKING VERSION
Direct database access to avoid import issues
"""

import time
import json
import random
import threading
from datetime import datetime, timedelta
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

print("=" * 80)
print("🚀 VIRTUAL ENGINE - DIRECT DATABASE ACCESS")
print("=" * 80)

# ====================== DIRECT DATABASE ======================
# Create database instance directly (not via import)

class SimpleDatabase:
    """Simple in-memory database for engine"""
    
    def __init__(self):
        self.positions = {}
        self.trade_history = {}
        print("✅ SimpleDatabase initialized (Direct Access)")
    
    def get_client(self, client_code):
        """Get client data"""
        if client_code not in self.positions:
            self._create_default_client(client_code)
        return self.positions[client_code]
    
    def _create_default_client(self, client_code):
        """Create default client"""
        self.positions[client_code] = {
            "client_code": client_code,
            "virtual_balance": 1000000.0,
            "total_pnl": 0.0,
            "trade_count": 0,
            "position_open": False,
            "bot_active": False,
            "cooling_until": None,
            "position_state": {
                "position_open": False,
                "entry_nifty": 0.0,
                "entry_time": None,
                "current_pnl": 0.0,
                "units": 2,
                "margin_used": 0.0,
                "buy_ce_strike": 0,
                "buy_pe_strike": 0,
                "sell_ce_strike": 0,
                "sell_pe_strike": 0
            }
        }
    
    def get_all_active_clients(self):
        """Get all active clients"""
        active = []
        for code, client in self.positions.items():
            if client.get("bot_active", False):
                # Skip cooling
                cooling = client.get("cooling_until")
                if cooling:
                    try:
                        cool_time = datetime.fromisoformat(cooling)
                        if datetime.now() < cool_time:
                            continue
                    except:
                        pass
                active.append(code)
        return active
    
    def set_bot_active(self, client_code, active=True):
        """Activate/deactivate bot"""
        client = self.get_client(client_code)
        client["bot_active"] = active
        return True

# GLOBAL DATABASE INSTANCE
db = SimpleDatabase()

# Pre-create test client
db.set_bot_active("FINS-CM4M", True)
print("✅ Pre-activated FINS-CM4M in engine database")

# ====================== ENGINE ======================
LOT_SIZE = 65
MARGIN_PER_LOT = 300000
RISK_PERCENT = 3.0

class TradingEngine:
    """Simple Trading Engine"""
    
    def __init__(self):
        self.is_running = False
        self.market_data = {
            'nifty_price': 25910.0,
            'nifty_iv': 15.0,
            'market_noise': 0.001
        }
        print(f"\n⚙️  TradingEngine Started")
        print(f"   Direct Database Access: ✅")
        print(f"   Active Client: FINS-CM4M")
    
    def process_all_clients(self):
        """Process all active clients"""
        if not self.is_running:
            return
        
        print(f"\n{'='*60}")
        print(f"🔄 ENGINE PROCESSING - {datetime.now().strftime('%H:%M:%S')}")
        print(f"{'='*60}")
        
        # Get active clients from DIRECT database
        active_clients = db.get_all_active_clients()
        print(f"📊 Active Clients (Direct DB): {active_clients}")
        print(f"   Count: {len(active_clients)}")
        
        if not active_clients:
            print("⏸️  No active clients to process")
            return
        
        print(f"📈 Market: NIFTY ₹{self.market_data['nifty_price']:,.2f}")
        
        for client_code in active_clients:
            print(f"\n👤 Processing: {client_code}")
            
            client = db.get_client(client_code)
            
            if client["position_open"]:
                print(f"   Position: OPEN")
                # Would check exit conditions here
            else:
                print(f"   Position: CLOSED")
                print(f"   AI Decision: ✅ APPROVED (Simulated)")
                print(f"   🎯 Would enter trade now!")
                
                # Simulate entry
                self.simulate_entry(client_code)
    
    def simulate_entry(self, client_code):
        """Simulate trade entry"""
        client = db.get_client(client_code)
        
        # Update position
        client["position_open"] = True
        client["position_state"].update({
            "position_open": True,
            "entry_nifty": self.market_data['nifty_price'],
            "entry_time": datetime.now().isoformat(),
            "units": 2
        })
        
        print(f"   ✅ ENTRY: ₹{self.market_data['nifty_price']:,.2f}")
        print(f"   ⏰ Time: {datetime.now().strftime('%H:%M:%S')}")
    
    def start_engine(self, interval=60):
        """Start engine"""
        print(f"\n🚀 STARTING ENGINE")
        print(f"   Interval: {interval} seconds")
        print(f"{'='*80}")
        
        self.is_running = True
        tick = 0
        
        try:
            while self.is_running:
                tick += 1
                print(f"\n🎯 TICK #{tick}")
                self.process_all_clients()
                time.sleep(interval)
        except KeyboardInterrupt:
            print("\n🛑 Engine stopped")
            self.is_running = False
    
    def stop_engine(self):
        """Stop engine"""
        self.is_running = False

# Create and start engine
engine = TradingEngine()

# Start in background thread
thread = threading.Thread(target=engine.start_engine, args=(60,))
thread.daemon = True
thread.start()

print("\n✅ Engine started in background!")
print("   Press Ctrl+C to stop")

# Keep main thread alive
try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    print("\n👋 Goodbye!")
    engine.stop_engine()
