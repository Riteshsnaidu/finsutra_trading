#!/usr/bin/env python3
"""
VIRTUAL TRADING ENGINE WITH REAL SHOONYA PRICES
Uses same API calls as your main trading_bot.py
"""

import time
import random
from datetime import datetime, time as dt_time, timedelta
from typing import Dict, List  # ✅ IMPORT ADDED
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

print("=" * 70)
print("🚀 VIRTUAL TRADING ENGINE - REAL SHOONYA PRICES")
print("=" * 70)

# ====================== TRY TO IMPORT SHOONYA API ======================
try:
    from NorenRestApiPy.NorenApi import NorenApi
    import pyotp
    SHOONYA_AVAILABLE = True
    print("✅ Shoonya API imported successfully")
    
    # Your Shoonya credentials (use environment variables)
    USER_ID = os.getenv("USER_ID", "")
    PASSWORD = os.getenv("PASSWORD", "")
    API_KEY = os.getenv("API_KEY", "")
    TOTP_SECRET = os.getenv("TOTP_SECRET", "")
    VENDOR_CODE = os.getenv("VENDOR_CODE", "")
    
    # Initialize Shoonya API (same as your trading_bot.py)
    api = NorenApi(
        host="https://api.shoonya.com/NorenWClientTP/",
        websocket='wss://api.shoonya.com/NorenWSTP/'
    )
    
    # Login function
    def shoonya_login():
        if not all([USER_ID, PASSWORD, API_KEY, TOTP_SECRET, VENDOR_CODE]):
            print("❌ Shoonya credentials missing")
            return False
        
        try:
            totp = pyotp.TOTP(TOTP_SECRET).now()
            res = api.login(
                userid=USER_ID,
                password=PASSWORD,
                twoFA=totp,
                vendor_code=VENDOR_CODE,
                api_secret=API_KEY,
                imei="abc1234"
            )
            if res and res.get("stat") == "Ok":
                print("✅ Shoonya Login Successful")
                return True
        except Exception as e:
            print(f"❌ Shoonya Login Failed: {e}")
        return False
    
    # LTP cache (same as your trading_bot.py)
    _ltp_cache = {}
    _ltp_cache_time = {}
    
    def get_ltp(sym):
        """Fetch LTP from Shoonya (same as your function)"""
        current_time = time.time()
        cached = _ltp_cache.get(sym)
        cached_time = _ltp_cache_time.get(sym, 0)
        
        if cached and (current_time - cached_time) < 3:
            return cached
        
        for retry in range(3):
            try:
                res = api.searchscrip(exchange="NFO", searchtext=sym)
                if res and res.get('values'):
                    q = api.get_quotes(exchange="NFO", token=res['values'][0]['token'])
                    ltp = float(q.get('lp') or q.get('ltp') or 0)
                    if ltp > 0:
                        _ltp_cache[sym] = ltp
                        _ltp_cache_time[sym] = current_time
                        return ltp
                time.sleep(1)
            except Exception as e:
                print(f"❌ Error fetching {sym}: {e}, retry {retry + 1}/3")
                time.sleep(1.5)
        
        return cached or 0
    
    def get_nifty_future_ltp():
        """Get Nifty Future LTP (same as your function)"""
        if "NIFTYFUT" in _ltp_cache:
            del _ltp_cache["NIFTYFUT"]
        
        search_terms = ["NIFTY", "NIFTYFUT", "NIFTY25", "NIFTY26"]
        for term in search_terms:
            cached_sym = f"{term}FUT"
            cached_val = _ltp_cache.get(cached_sym)
            if cached_val and 15000 < cached_val < 40000:
                print(f"📊 Using cached FUT: {cached_val}")
                return cached_val
        
        for term in search_terms:
            try:
                res = api.searchscrip(exchange="NFO", searchtext=term)
                if not res or not res.get('values'): 
                    continue
                
                for item in res['values']:
                    tsym = item.get('tsym', '')
                    if tsym and tsym.endswith('F') and 'NIFTY' in tsym and 'W' not in tsym:
                        ltp = get_ltp(tsym)
                        if 15000 < ltp < 40000:
                            print(f"📊 Future LTP found → {tsym} @ {ltp}")
                            _ltp_cache["NIFTYFUT"] = ltp
                            _ltp_cache_time["NIFTYFUT"] = time.time()
                            return ltp
            except Exception as e:
                print(f"❌ Error searching {term}: {e}")
                continue
        
        # Fallback to Nifty Index
        try:
            idx = api.get_quotes(exchange="NSE", token="26000")
            ltp = float(idx.get('lp') or idx.get('ltp') or 0)
            if ltp > 15000:
                _ltp_cache["NIFTYINDEX"] = ltp
                _ltp_cache_time["NIFTYINDEX"] = time.time()
                return ltp
        except Exception as e:
            print(f"❌ Error fetching NSE index: {e}")
        
        return 0
    
except ImportError as e:
    print(f"⚠️  Shoonya API not available: {e}")
    print("⚠️  Using simulated data")
    SHOONYA_AVAILABLE = False
    api = None
    get_nifty_future_ltp = None
    get_ltp = None

# ====================== IMPORT OUR MODULES ======================
try:
    from db.virtual_positions import VirtualPositionManager
    MONGO_AVAILABLE = True
    print("✅ VirtualPositionManager imported")
except ImportError as e:
    print(f"❌ Import error: {e}")
    MONGO_AVAILABLE = False

# ====================== CONFIGURATION ======================
LOT_SIZE = 75
RISK_PERCENT = 3.0
MARGIN_PER_LOT = 300000.0

class VirtualEngineReal:
    """Virtual Engine with REAL Shoonya prices"""
    
    def __init__(self, tick_interval: int = 30):
        self.tick_interval = tick_interval
        self.is_running = False
        
        # Initialize Shoonya
        self.shoonya_logged_in = False
        if SHOONYA_AVAILABLE:
            self.shoonya_logged_in = shoonya_login()
        
        # Initialize Position Manager
        print("🔄 Initializing systems...")
        if MONGO_AVAILABLE:
            try:
                self.position_manager = VirtualPositionManager()
                print("✅ VirtualPositionManager initialized")
            except Exception as e:
                print(f"❌ Position Manager failed: {e}")
                self.position_manager = None
        else:
            self.position_manager = None
        
        # Simple AI
        class SimpleAI:
            def allow_entry(self, iv_now, iv_prev, noise):
                return iv_now < 20.0 and noise < 0.002
            def update_after_trade(self, pnl, trade_details):
                print(f"🤖 AI: Trade P&L: ₹{pnl:+,.2f}")
        
        self.ai = SimpleAI()
        
        # Market data
        self.market_data = {
            'nifty_ltp': 0.0,
            'last_update': None,
            'iv': 15.0,
            'noise': 0.001,
            'atm_strike': 0
        }
        
        self.iv_history = [15.0, 14.8, 15.2, 15.1]
        
        print("=" * 70)
        print("📡 DATA SOURCE STATUS:")
        print(f"   Shoonya API: {'✅ CONNECTED' if self.shoonya_logged_in else '❌ NOT AVAILABLE'}")
        print(f"   MongoDB: {'✅ CONNECTED' if self.position_manager else '❌ NOT AVAILABLE'}")
        print(f"   Tick Interval: {tick_interval} seconds")
        print(f"   Lot Size: {LOT_SIZE}")
        print("=" * 70)
    
    def get_ist_time(self):
        """Get current IST time"""
        utc_now = datetime.utcnow()
        return utc_now + timedelta(hours=5, minutes=30)
    
    def is_market_hours(self) -> bool:
        """Check market hours"""
        ist_now = self.get_ist_time()
        
        # For testing, always return True
        print(f"🕐 IST Time: {ist_now.strftime('%H:%M:%S')}")
        print("🧪 TEST MODE: Market hours ignored")
        return True  # Always true for testing
    
    def fetch_market_data(self):
        """Fetch REAL market data from Shoonya"""
        if self.shoonya_logged_in and SHOONYA_AVAILABLE:
            try:
                # Get REAL Nifty Future price
                real_price = get_nifty_future_ltp()
                
                if real_price and 15000 < real_price < 40000:
                    print(f"📡 REAL SHOONYA PRICE: ₹{real_price:,.2f}")
                    
                    self.market_data = {
                        'nifty_ltp': real_price,
                        'last_update': datetime.now(),
                        'iv': random.uniform(13.5, 16.5),
                        'noise': random.uniform(0.0009, 0.0016),
                        'atm_strike': self._calculate_atm_strike(real_price)
                    }
                else:
                    print(f"⚠️  Invalid price from Shoonya: {real_price}")
                    self._simulate_market_data()
                    
            except Exception as e:
                print(f"❌ Shoonya API error: {e}")
                self._simulate_market_data()
        else:
            self._simulate_market_data()
        
        # Update IV history
        self.iv_history.append(self.market_data['iv'])
        if len(self.iv_history) > 50:
            self.iv_history = self.iv_history[-50:]
        
        print(f"📊 MARKET DATA:")
        print(f"   NIFTY: ₹{self.market_data['nifty_ltp']:,.2f}")
        print(f"   IV: {self.market_data['iv']:.1f}%")
        print(f"   ATM: {self.market_data['atm_strike']}")
    
    def _simulate_market_data(self):
        """Simulate market data when Shoonya not available"""
        base_price = 25889.0  # Current real Nifty price
        
        ist_now = self.get_ist_time()
        current_hour = ist_now.hour
        
        if 9 <= current_hour < 10:
            movement = random.uniform(-120, 180)
        elif 10 <= current_hour < 14:
            movement = random.uniform(-80, 120)
        elif 14 <= current_hour < 15:
            movement = random.uniform(-100, 100)
        elif 15 <= current_hour < 15.5:
            movement = random.uniform(-150, 80)
        else:
            movement = random.uniform(-30, 30)
        
        current_price = base_price + movement
        
        self.market_data = {
            'nifty_ltp': current_price,
            'last_update': datetime.now(),
            'iv': random.uniform(13.5, 16.5),
            'noise': random.uniform(0.0009, 0.0016),
            'atm_strike': self._calculate_atm_strike(current_price)
        }
        
        print(f"📊 SIMULATED PRICE: ₹{current_price:,.2f}")
    
    def _calculate_atm_strike(self, nifty_price: float) -> int:
        """Calculate ATM strike (XX50) - SAME AS YOUR BOT"""
        atm = round(nifty_price / 50) * 50
        if atm % 100 != 50:
            atm = atm + 50 if (atm % 100) < 50 else atm - 50
        return atm
    
    def get_active_clients(self) -> List[Dict]:
        """Get active clients"""
        if self.position_manager and hasattr(self.position_manager, 'db'):
            try:
                accounts = list(self.position_manager.db.virtual_positions.find({
                    'status': 'active',
                    'trade_mode': 'virtual'
                }))
                print(f"👥 Found {len(accounts)} active clients")
                return accounts
            except Exception as e:
                print(f"❌ DB error: {e}")
        
        # Test client
        return [{
            'client_code': 'FINS-CM4M',
            'selected_units': 2,
            'virtual_balance': 1000000,
            'status': 'active',
            'trade_mode': 'virtual',
            'position_state': {'position_open': False},
            'total_pnl': 0
        }]
    
    def process_client(self, client_account: Dict):
        """Process client"""
        code = client_account.get('client_code', 'UNKNOWN')
        
        try:
            position_state = client_account.get('position_state', {})
            
            if position_state.get('position_open', False):
                self._process_open_position(client_account)
            else:
                self._check_for_entry(client_account)
                
        except Exception as e:
            print(f"❌ Error processing {code}: {e}")
    
    def _calculate_current_mtm(self, client_account: Dict) -> float:
        """Calculate MTM"""
        position_state = client_account.get('position_state', {})
        
        if not position_state.get('position_open', False):
            return 0.0

        entry_nifty = position_state.get('current_nifty_ltp', 0)
        if entry_nifty == 0:
            return 0.0

        current_nifty = self.market_data['nifty_ltp']
        selected_units = client_account.get('selected_units', 1)
        
        # Realistic MTM calculation
        points_move = current_nifty - entry_nifty
        mtm = points_move * LOT_SIZE * selected_units * 0.08
        
        return mtm
    
    def _process_open_position(self, client_account: Dict):
        """Process open position"""
        code = client_account.get('client_code', 'UNKNOWN')
        current_mtm = self._calculate_current_mtm(client_account)
        
        print(f"💰 {code}: MTM = ₹{current_mtm:+,.2f}")
        
        # Update DB
        if self.position_manager and hasattr(self.position_manager, 'db'):
            try:
                self.position_manager.db.virtual_positions.update_one(
                    {'client_code': code},
                    {'$set': {
                        'position_state.current_mtm': current_mtm,
                        'position_state.current_nifty_ltp': self.market_data['nifty_ltp'],
                        'position_state.last_mtm_update': datetime.now().isoformat(),
                        'updated_at': datetime.now()
                    }}
                )
            except Exception as e:
                print(f"   ❌ DB update failed: {e}")
        
        # Check exit conditions
        if self._check_exit_conditions(client_account, current_mtm):
            self._execute_exit(client_account, current_mtm)
    
    def _check_exit_conditions(self, client_account: Dict, current_mtm: float) -> bool:
        """Check exit conditions - SAME AS YOUR BOT"""
        code = client_account.get('client_code', 'UNKNOWN')
        position_state = client_account.get('position_state', {})
        selected_units = client_account.get('selected_units', 1)
        
        exit_reasons = []
        max_loss_value = MARGIN_PER_LOT * selected_units * (RISK_PERCENT / 100.0)
        
        short_ce = position_state.get('short_ce_strike', 0)
        short_pe = position_state.get('short_pe_strike', 0)
        current_nifty = self.market_data['nifty_ltp']
        
        # 15-Point Breach (from your bot)
        if short_ce > 0 and current_nifty >= (short_ce - 15):
            exit_reasons.append("15-Point Breach (CE)")
        
        if short_pe > 0 and current_nifty <= (short_pe + 15):
            exit_reasons.append("15-Point Breach (PE)")
        
        # Max Loss (3%)
        if current_mtm <= -max_loss_value:
            exit_reasons.append(f"Max Loss (₹{-current_mtm:,.0f})")
        
        # Profit Target (6%)
        if current_mtm >= max_loss_value * 2:
            exit_reasons.append(f"Profit Target (₹{current_mtm:,.0f})")
        
        if exit_reasons:
            print(f"🚨 {code}: EXIT - {', '.join(exit_reasons)}")
            return True
        
        return False
    
    def _execute_exit(self, client_account: Dict, pnl_amount: float):
        """Execute exit"""
        code = client_account.get('client_code', 'UNKNOWN')
        
        print(f"📤 {code}: EXIT with P&L ₹{pnl_amount:+,.2f}")
        
        if self.position_manager and hasattr(self.position_manager, 'db'):
            try:
                position_state = client_account.get('position_state', {})
                update_data = {
                    'position_state.position_open': False,
                    'position_state.realized_mtm': position_state.get('realized_mtm', 0) + pnl_amount,
                    'position_state.current_mtm': 0.0,
                    'status': 'idle',
                    'total_pnl': client_account.get('total_pnl', 0) + pnl_amount,
                    'updated_at': datetime.now()
                }
                
                if pnl_amount < 0:
                    update_data['cooling_until'] = datetime.now() + timedelta(minutes=30)
                    print(f"⏳ {code}: 30-min cooling")
                
                self.position_manager.db.virtual_positions.update_one(
                    {'client_code': code},
                    {'$set': update_data}
                )
                
                print(f"✅ {code}: Position closed")
                
            except Exception as e:
                print(f"❌ Exit failed: {e}")
        else:
            print(f"📤 SIMULATION: Exit at ₹{self.market_data['nifty_ltp']:,.2f}")
    
    def _check_for_entry(self, client_account: Dict):
        """Check for entry"""
        code = client_account.get('client_code', 'UNKNOWN')
        
        print(f"🔍 {code}: Checking entry...")
        
        # Check cooling
        cooling_until = client_account.get('cooling_until')
        if cooling_until:
            if isinstance(cooling_until, str):
                cooling_until = datetime.fromisoformat(cooling_until.replace('Z', '+00:00'))
            
            if cooling_until > datetime.now():
                mins_left = (cooling_until - datetime.now()).seconds // 60
                print(f"⏳ {code}: Cooling ({mins_left} min left)")
                return
        
        # Check balance
        virtual_balance = client_account.get('virtual_balance', 0)
        selected_units = client_account.get('selected_units', 1)
        required_margin = MARGIN_PER_LOT * selected_units * 0.1
        
        if virtual_balance < required_margin:
            print(f"💰 {code}: Insufficient balance")
            return
        
        # AI check (same as your bot)
        iv_now = self.market_data['iv']
        iv_prev = self.iv_history[-2] if len(self.iv_history) >= 2 else iv_now
        noise = self.market_data['noise']
        
        # IV spike check (from your bot)
        if len(self.iv_history) >= 2 and iv_now > self.iv_history[-2] * 1.15:
            print(f"🤖 {code}: IV spike blocked")
            return
        
        if self.ai.allow_entry(iv_now, iv_prev, noise):
            # 60% chance to enter
            if random.random() > 0.4:
                self._execute_entry(client_account)
            else:
                print(f"⏸️  {code}: Waiting for better setup")
        else:
            print(f"🤖 {code}: AI blocked entry (IV: {iv_now:.1f}%)")
    
    def _execute_entry(self, client_account: Dict):
        """Execute entry - SAME STRUCTURE AS YOUR BOT"""
        code = client_account.get('client_code', 'UNKNOWN')
        selected_units = client_account.get('selected_units', 1)
        
        current_nifty = self.market_data['nifty_ltp']
        atm = self.market_data['atm_strike']
        
        print(f"📥 {code}: ENTRY at ₹{current_nifty:,.2f}")
        print(f"   ATM: {atm}, Units: {selected_units}")
        
        # Iron Condor strikes (same as your bot)
        buy_ce = atm - 50
        buy_pe = atm + 50
        short_ce = atm + 200
        short_pe = atm - 200
        
        if self.position_manager and hasattr(self.position_manager, 'db'):
            try:
                position_data = {
                    'position_state.position_open': True,
                    'position_state.entry_time': datetime.now().isoformat(),
                    'position_state.current_expiry': self._get_expiry_string(),
                    'position_state.buy_ce_strike': buy_ce,
                    'position_state.buy_pe_strike': buy_pe,
                    'position_state.short_ce_strike': short_ce,
                    'position_state.short_pe_strike': short_pe,
                    'position_state.current_nifty_ltp': current_nifty,
                    'position_state.current_mtm': 0.0,
                    'position_state.entry_combined_premium': random.uniform(200, 300),
                    'status': 'active',
                    'updated_at': datetime.now()
                }
                
                self.position_manager.db.virtual_positions.update_one(
                    {'client_code': code},
                    {'$set': position_data}
                )
                
                print(f"✅ {code}: Position entered")
                print(f"   BUY: {buy_ce}CE + {buy_pe}PE")
                print(f"   SELL: {short_ce}CE + {short_pe}PE")
                
            except Exception as e:
                print(f"❌ Entry failed: {e}")
        else:
            print(f"🎯 SIMULATION: Position entered")
    
    def _get_expiry_string(self) -> str:
        """Get expiry date"""
        today = datetime.now()
        days_ahead = (3 - today.weekday()) % 7  # Thursday is 3
        if days_ahead == 0:
            days_ahead = 7
        expiry_date = today + timedelta(days=days_ahead)
        return expiry_date.strftime("%d%b%y").upper()
    
    def process_tick(self):
        """Process one tick"""
        print("\n" + "=" * 70)
        print(f"⏰ TICK - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 70)
        
        if not self.is_market_hours():
            print("🏪 Market closed")
            return
        
        # Fetch REAL market data from Shoonya
        self.fetch_market_data()
        
        # Get active clients
        clients = self.get_active_clients()
        
        # Process each client
        for client in clients:
            self.process_client(client)
        
        print(f"✅ Tick completed - {len(clients)} clients processed")
    
    def run(self):
        """Main loop"""
        self.is_running = True
        print("\n🚀 VIRTUAL ENGINE STARTED WITH SHOONYA API")
        print("   Press Ctrl+C to stop\n")
        
        try:
            tick_count = 0
            while self.is_running:
                start_time = time.time()
                tick_count += 1
                
                print(f"\n🎯 TICK #{tick_count}")
                self.process_tick()
                
                elapsed = time.time() - start_time
                wait_time = max(0, self.tick_interval - elapsed)
                
                if wait_time > 0:
                    print(f"\n⏳ Next tick in {wait_time:.0f} seconds...")
                    time.sleep(wait_time)
        
        except KeyboardInterrupt:
            print("\n\n🛑 Stopped by user")
        except Exception as e:
            print(f"\n💥 Error: {e}")
        finally:
            self.is_running = False
            print("\n✅ Engine stopped")

# Run the engine
if __name__ == "__main__":
    engine = VirtualEngineReal(tick_interval=30)
    engine.run()
