#!/usr/bin/env python3
"""
VIRTUAL TRADING ENGINE - UPDATED FOR FLASK INTEGRATION
Original file modified for Database integration
"""

import time
import json
import random
import threading
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import sys
import os

# Import database manager
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from db.virtual_positions import vpm

print("=" * 80)
print("🎯 VIRTUAL TRADING ENGINE - FLASK INTEGRATION READY")
print("=" * 80)
print("✅ Connected to Flask Database")
print("✅ Multi-Client Processing")
print("✅ 24x7 Always Running")
print("=" * 80)

# ====================== CONFIGURATION ======================
LOT_SIZE = 65
MARGIN_PER_LOT = 300000
RISK_PERCENT = 3.0
COOLING_PERIOD_MINUTES = 30

class MultiClientTradingEngine:
    """Main Trading Engine - Updated for Flask Integration"""
    
    def __init__(self):
        self.is_running = False
        self.market_data = {
            'nifty_price': 0.0,
            'nifty_iv': 0.0,
            'market_noise': 0.0,
            'timestamp': None,
            'atm_strike': 0
        }
        self.price_history = []
        
        print(f"\n⚙️  Engine Initialized (Database Connected)")
        print(f"   Lot Size: {LOT_SIZE}")
        print(f"   Max Risk: {RISK_PERCENT}%")
        print(f"   Cooling: {COOLING_PERIOD_MINUTES}min (manual exit only)")
        print("=" * 80)
    
    # ====================== MARKET DATA ======================
    
    def connect_shoonya(self):
        """Connect to REAL Shoonya API"""
        try:
            from NorenRestApiPy.NorenApi import NorenApi
            import pyotp
            
            USER_ID = os.getenv("USER_ID", "")
            PASSWORD = os.getenv("PASSWORD", "")
            API_KEY = os.getenv("API_KEY", "")
            TOTP_SECRET = os.getenv("TOTP_SECRET", "")
            VENDOR_CODE = os.getenv("VENDOR_CODE", "")
            
            if not all([USER_ID, PASSWORD, API_KEY, TOTP_SECRET, VENDOR_CODE]):
                print("❌ Shoonya credentials missing")
                return False
            
            self.api = NorenApi(
                host="https://api.shoonya.com/NorenWClientTP/",
                websocket='wss://api.shoonya.com/NorenWSTP/'
            )
            
            totp = pyotp.TOTP(TOTP_SECRET).now()
            res = self.api.login(
                userid=USER_ID,
                password=PASSWORD,
                twoFA=totp,
                vendor_code=VENDOR_CODE,
                api_secret=API_KEY,
                imei="abc1234"
            )
            
            if res and res.get("stat") == "Ok":
                print("✅ Connected to REAL Shoonya API")
                return True
                
        except Exception as e:
            print(f"❌ Shoonya connection failed: {e}")
        
        return False
    
    def get_real_nifty_price(self):
        """Get REAL Nifty price"""
        try:
            if hasattr(self, 'api'):
                res = self.api.searchscrip(exchange="NFO", searchtext="NIFTY")
                if res and res.get('values'):
                    for item in res['values']:
                        tsym = item.get('tsym', '')
                        if 'NIFTY' in tsym and 'F' in tsym and 'W' not in tsym:
                            q = self.api.get_quotes(exchange="NFO", token=item['token'])
                            price = float(q.get('lp') or q.get('ltp') or 0)
                            if 15000 < price < 40000:
                                return price
                
                idx = self.api.get_quotes(exchange="NSE", token="26000")
                price = float(idx.get('lp') or idx.get('ltp') or 0)
                if price > 15000:
                    return price
        
        except Exception as e:
            print(f"❌ Error fetching Nifty: {e}")
        
        # Fallback simulation
        if not self.price_history:
            base = 25889.0
        else:
            base = self.price_history[-1]
        
        movement = random.uniform(-80, 80)
        price = base + movement
        return price
    
    def calculate_real_iv(self, atm_strike):
        """Calculate REAL IV"""
        try:
            if hasattr(self, 'api'):
                ce_symbol = f"NIFTY30DEC25C{atm_strike}"
                pe_symbol = f"NIFTY30DEC25P{atm_strike}"
                
                ce_quote = self.api.get_quotes(exchange="NFO", token=ce_symbol)
                pe_quote = self.api.get_quotes(exchange="NFO", token=pe_symbol)
                
                ce_iv = float(ce_quote.get('iv') or 0)
                pe_iv = float(pe_quote.get('iv') or 0)
                
                if ce_iv > 0 and pe_iv > 0:
                    return (ce_iv + pe_iv) / 2
        
        except Exception as e:
            print(f"❌ Error calculating IV: {e}")
        
        return random.uniform(13.5, 16.5)
    
    def calculate_market_noise(self):
        """Calculate market noise"""
        if len(self.price_history) < 10:
            return 0.001
        
        returns = []
        for i in range(1, len(self.price_history)):
            ret = abs((self.price_history[i] - self.price_history[i-1]) / self.price_history[i-1])
            returns.append(ret)
        
        return sum(returns) / len(returns)
    
    def update_market_data(self):
        """Update all market data"""
        nifty_price = self.get_real_nifty_price()
        
        self.price_history.append(nifty_price)
        if len(self.price_history) > 100:
            self.price_history.pop(0)
        
        atm_strike = round(nifty_price / 50) * 50
        current_iv = self.calculate_real_iv(atm_strike)
        current_noise = self.calculate_market_noise()
        
        self.market_data = {
            'nifty_price': nifty_price,
            'nifty_iv': current_iv,
            'market_noise': current_noise,
            'timestamp': datetime.now(),
            'atm_strike': atm_strike
        }
        
        return self.market_data
    
    # ====================== AI DECISION ======================
    
    def ai_entry_decision(self, client_code, market_data):
        """AI decision for entry"""
        client = vpm.get_client(client_code)
        if not client:
            return False, {'decision': 'Client not found'}
        
        ai_log = {
            'timestamp': datetime.now().isoformat(),
            'client': client_code,
            'price': market_data['nifty_price'],
            'iv': market_data['nifty_iv'],
            'noise': market_data['market_noise'],
            'decision': None
        }
        
        # 1. IV Check
        if market_data['nifty_iv'] > 20:
            ai_log['decision'] = 'REJECT: IV > 20'
            return False, ai_log
        
        # 2. Noise Check
        if market_data['market_noise'] > 0.002:
            ai_log['decision'] = 'REJECT: Noise > 0.002'
            return False, ai_log
        
        # 3. ATM Check - ALLOW ALL (XX00 and XX50 both)
        # ✅ Removed strict ATM condition as discussed
        
        # 4. Balance Check
        units = client['position_state']['units']
        margin_required = MARGIN_PER_LOT * units * 0.1
        if client['virtual_balance'] < margin_required:
            ai_log['decision'] = f'REJECT: Low balance ₹{client["virtual_balance"]:,.0f}'
            return False, ai_log
        
        ai_log['decision'] = 'APPROVE: Entry conditions met'
        return True, ai_log
    
    # ====================== TRADING FUNCTIONS ======================
    
    def enter_trade_for_client(self, client_code, market_data):
        """Enter trade for specific client"""
        client = vpm.get_client(client_code)
        if not client:
            return False
        
        if client['position_open']:
            return False
        
        atm = market_data['atm_strike']
        units = client['position_state']['units']
        
        # Prepare position data
        position_data = {
            "entry_nifty": market_data['nifty_price'],
            "units": units,
            "margin_used": MARGIN_PER_LOT * units * 0.1,
            "buy_ce_strike": atm - 50,
            "buy_pe_strike": atm + 50,
            "sell_ce_strike": atm + 200,
            "sell_pe_strike": atm - 200
        }
        
        # Open position in database
        success = vpm.open_position(client_code, position_data)
        
        if success:
            print(f"✅ [{client_code}] TRADE ENTERED")
            print(f"   Entry: ₹{market_data['nifty_price']:,.2f}")
            print(f"   ATM: {atm}")
            print(f"   Units: {units}")
            print(f"   Margin: ₹{position_data['margin_used']:,.0f}")
        
        return success
    
    def calculate_client_pnl(self, client_code, current_price):
        """Calculate P&L for specific client"""
        client = vpm.get_client(client_code)
        if not client or not client['position_open']:
            return 0.0
        
        entry_price = client['position_state']['entry_nifty']
        points_move = current_price - entry_price
        units = client['position_state']['units']
        
        pnl = points_move * LOT_SIZE * units * 0.08
        
        # Update P&L in database
        vpm.update_position_pnl(client_code, pnl)
        
        return pnl
    
    def check_exit_conditions(self, client_code, market_data):
        """Check exit conditions for specific client"""
        client = vpm.get_client(client_code)
        if not client or not client['position_open']:
            return None, []
        
        current_price = market_data['nifty_price']
        current_pnl = self.calculate_client_pnl(client_code, current_price)
        exit_reasons = []
        
        # ✅ ONLY 2 CONDITIONS (Profit target removed)
        # 1. Max Loss (3%)
        units = client['position_state']['units']
        max_loss = MARGIN_PER_LOT * units * (RISK_PERCENT / 100.0)
        if current_pnl <= -max_loss:
            exit_reasons.append(f"Max Loss: ₹{-current_pnl:,.0f}")
        
        # 2. 15-Point Breach
        pos_state = client['position_state']
        if current_price >= (pos_state['sell_ce_strike'] - 15):
            exit_reasons.append("15-Point Breach (CE side)")
        
        if current_price <= (pos_state['sell_pe_strike'] + 15):
            exit_reasons.append("15-Point Breach (PE side)")
        
        if exit_reasons:
            return current_pnl, exit_reasons
        
        return None, []
    
    def exit_trade_for_client(self, client_code, exit_price, pnl, reasons, is_manual=False):
        """Exit trade for specific client"""
        # Prepare exit data
        exit_data = {
            "exit_price": exit_price,
            "pnl": pnl,
            "reasons": reasons
        }
        
        # Close position in database
        success = vpm.close_position(client_code, exit_data, is_manual)
        
        if success:
            exit_type = "MANUAL" if is_manual else "AUTO"
            print(f"📤 [{client_code}] TRADE EXITED ({exit_type})")
            print(f"   Exit: ₹{exit_price:,.2f}")
            print(f"   P&L: ₹{pnl:+,.2f}")
            print(f"   Reasons: {', '.join(reasons)}")
        
        return success
    
    # ====================== ENGINE PROCESSING ======================
    
    def process_all_clients(self):
        """Process ALL active clients"""
        if not self.is_running:
            return
        
        print(f"\n{'='*60}")
        print(f"🔄 ENGINE PROCESSING - {datetime.now().strftime('%H:%M:%S')}")
        print(f"{'='*60}")
        
        # Get market data
        market_data = self.update_market_data()
        
        print(f"📊 MARKET: NIFTY ₹{market_data['nifty_price']:,.2f} | "
              f"IV: {market_data['nifty_iv']:.1f}% | "
              f"Noise: {market_data['market_noise']:.4f}")
        
        # Get all active clients from database
        active_clients = vpm.get_all_active_clients()
        
        if not active_clients:
            print("⏸️  No active clients to process")
            return
        
        print(f"👥 Active Clients: {len(active_clients)}")
        
        for client_code in active_clients:
            print(f"\n👤 Processing: {client_code}")
            
            client = vpm.get_client(client_code)
            if not client:
                continue
            
            if client['position_open']:
                # Check exit conditions
                exit_pnl, exit_reasons = self.check_exit_conditions(client_code, market_data)
                
                if exit_reasons:
                    self.exit_trade_for_client(
                        client_code,
                        market_data['nifty_price'],
                        exit_pnl,
                        exit_reasons,
                        is_manual=False  # Auto exit, no cooling
                    )
                else:
                    # Show current status
                    current_pnl = self.calculate_client_pnl(client_code, market_data['nifty_price'])
                    entry_price = client['position_state']['entry_nifty']
                    points_move = market_data['nifty_price'] - entry_price
                    
                    print(f"   Position: OPEN")
                    print(f"   Entry: ₹{entry_price:,.2f}")
                    print(f"   Move: {points_move:+.0f} points")
                    print(f"   P&L: ₹{current_pnl:+,.2f}")
                    
            else:
                # Check for entry
                ai_approval, ai_log = self.ai_entry_decision(client_code, market_data)
                
                print(f"   Position: CLOSED")
                print(f"   AI Decision: {ai_log['decision']}")
                
                if ai_approval:
                    # 60% chance to enter (as per original logic)
                    if random.random() > 0.4:
                        self.enter_trade_for_client(client_code, market_data)
                    else:
                        print(f"   ⏸️  Waiting for better setup")
    
    # ====================== ENGINE CONTROL ======================
    
    def start_engine(self, interval_seconds=60):
        """Start the main engine loop"""
        print(f"\n🚀 STARTING ENGINE (Always Running)")
        print(f"   Processing interval: {interval_seconds} seconds")
        print("=" * 80)
        
        self.is_running = True
        
        # Connect to real data
        if not self.connect_shoonya():
            print("⚠️  Using simulated data (Shoonya not available)")
        
        try:
            tick_count = 0
            
            while self.is_running:
                tick_count += 1
                
                print(f"\n🎯 ENGINE TICK #{tick_count}")
                print(f"   Time: {datetime.now().strftime('%H:%M:%S')}")
                
                self.process_all_clients()
                
                print(f"\n⏳ Next tick in {interval_seconds} seconds...")
                time.sleep(interval_seconds)
        
        except KeyboardInterrupt:
            print("\n\n🛑 Engine stopped by user")
            self.is_running = False
    
    def stop_engine(self):
        """Stop the engine"""
        self.is_running = False
        print(f"\n🛑 Engine stopped")
    
    # ====================== FLASK API FUNCTIONS ======================
    
    def get_client_status(self, client_code):
        """Get client status for Flask frontend"""
        return vpm.get_client_display_data(client_code)
    
    def activate_client_bot(self, client_code):
        """Activate bot for client (Flask API se call hoga)"""
        return vpm.set_bot_active(client_code, True)
    
    def deactivate_client_bot(self, client_code):
        """Deactivate bot for client"""
        return vpm.set_bot_active(client_code, False)
    
    def manual_exit_client(self, client_code, reason="Manual Exit"):
        """Manual exit for client (Emergency exit button)"""
        client = vpm.get_client(client_code)
        if not client or not client['position_open']:
            return False
        
        # Get current market data
        current_price = self.market_data.get('nifty_price', 0)
        if current_price == 0:
            current_price = self.get_real_nifty_price()
        
        current_pnl = self.calculate_client_pnl(client_code, current_price)
        
        # Exit with cooling period
        success = self.exit_trade_for_client(
            client_code,
            current_price,
            current_pnl,
            [reason],
            is_manual=True  # ✅ Cooling period triggered
        )
        
        return success

# Global engine instance
engine_instance = None

def get_engine():
    """Get or create engine instance"""
    global engine_instance
    if engine_instance is None:
        engine_instance = MultiClientTradingEngine()
    return engine_instance

# ====================== MAIN EXECUTION ======================
if __name__ == "__main__":
    # Test the engine
    engine = get_engine()
    
    print("\n📋 Engine Control Commands:")
    print("   start    - Start engine")
    print("   status   - Show status")
    print("   exit [client] - Manual exit")
    print("   activate [client] - Activate bot")
    print("   deactivate [client] - Deactivate bot")
    print("   stop     - Stop engine")
    print("   quit     - Exit program")
    
    while True:
        try:
            command = input("\n🎯 Engine Command: ").strip().lower()
            
            if command == "start":
                import threading
                engine_thread = threading.Thread(target=engine.start_engine, args=(60,))
                engine_thread.daemon = True
                engine_thread.start()
                print("✅ Engine started in background")
                
            elif command == "status":
                active_clients = vpm.get_all_active_clients()
                print(f"🤖 Active Clients: {len(active_clients)}")
                for client in active_clients:
                    status = engine.get_client_status(client)
                    pos = "🟢 OPEN" if status['position']['open'] else "⚪ CLOSED"
                    print(f"  {client}: {pos} | P&L: ₹{status['total_pnl']:+,.0f}")
                
            elif command.startswith("exit "):
                parts = command.split()
                if len(parts) >= 2:
                    client_code = parts[1].upper()
                    engine.manual_exit_client(client_code, "Manual Command")
                    
            elif command.startswith("activate "):
                parts = command.split()
                if len(parts) >= 2:
                    client_code = parts[1].upper()
                    engine.activate_client_bot(client_code)
                    
            elif command.startswith("deactivate "):
                parts = command.split()
                if len(parts) >= 2:
                    client_code = parts[1].upper()
                    engine.deactivate_client_bot(client_code)
                    
            elif command == "stop":
                engine.stop_engine()
                print("✅ Engine stopped")
                
            elif command == "quit":
                engine.stop_engine()
                print("👋 Goodbye!")
                break
                
            else:
                print("❌ Unknown command")
                
        except KeyboardInterrupt:
            print("\n👋 Goodbye!")
            engine.stop_engine()
            break
        except Exception as e:
            print(f"❌ Error: {e}")
