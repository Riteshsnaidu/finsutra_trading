#!/usr/bin/env python3
"""
SIMPLE VIRTUAL ENGINE - Easy to understand
"""

import time
import random
from datetime import datetime

print("=" * 80)
print("🎯 SIMPLE VIRTUAL ENGINE")
print("=" * 80)

# Simple database
clients = {
    "FINS-CM4M": {
        "bot_active": True,
        "position_open": False,
        "balance": 1000000,
        "pnl": 0
    }
}

class SimpleEngine:
    def __init__(self):
        self.running = False
        self.nifty_price = 25910
        
    def process_clients(self):
        print(f"\n⏰ TICK - {datetime.now().strftime('%H:%M:%S')}")
        print(f"📈 NIFTY: ₹{self.nifty_price:,}")
        
        active_clients = [code for code, client in clients.items() if client["bot_active"]]
        print(f"🤖 Active Clients: {active_clients}")
        
        if not active_clients:
            print("⏸️  No active clients")
            return
        
        for client_code in active_clients:
            print(f"\n👤 Processing: {client_code}")
            client = clients[client_code]
            
            if client["position_open"]:
                print("   Position: OPEN")
                print(f"   P&L: ₹{client['pnl']:+,}")
            else:
                print("   Position: CLOSED")
                
                # Simple AI decision
                if self.nifty_price > 25000 and self.nifty_price < 27000:
                    print("   ✅ AI: ENTRY APPROVED")
                    
                    # 50% chance to enter
                    if random.random() > 0.5:
                        print("   🎯 ENTERING TRADE!")
                        client["position_open"] = True
                        client["entry_price"] = self.nifty_price
                        client["entry_time"] = datetime.now().strftime('%H:%M:%S')
                    else:
                        print("   ⏸️  Waiting for better setup")
                else:
                    print("   ❌ AI: Market not suitable")
    
    def start(self):
        print("\n🚀 ENGINE STARTED")
        print("   Press Ctrl+C to stop")
        print("=" * 80)
        
        self.running = True
        tick = 0
        
        try:
            while self.running:
                tick += 1
                print(f"\n🔁 TICK #{tick}")
                
                # Update market
                self.nifty_price += random.uniform(-50, 50)
                
                # Process clients
                self.process_clients()
                
                # Wait
                time.sleep(10)  # 10 seconds for testing
                
        except KeyboardInterrupt:
            print("\n🛑 Engine stopped")
    
    def stop(self):
        self.running = False

# Run engine
engine = SimpleEngine()
engine.start()
