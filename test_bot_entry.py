#!/usr/bin/env python3
"""
QUICK BOT ENTRY TEST - Market hours bypass
"""

import os
import json
import time
from datetime import datetime
from pathlib import Path

# Disable market hour check temporarily
def force_market_open():
    print("✅ MARKET CHECK BYPASSED - Always open for testing")
    return True

# Create test client directory
client_id = "riteshsnaidu_at_gmail_com"
test_dir = Path("workspace/finsutra_trading/clients") / client_id
test_dir.mkdir(parents=True, exist_ok=True)

# Create config.json
config = {
    "client_id": client_id,
    "name": "Ritesh Test",
    "email": "riteshsnaidu@gmail.com",
    "units": 1,
    "bot_active": True,
    "paper_trade": True,
    "trade_mode": "virtual",
    "created_at": datetime.now().isoformat(),
    "updated_at": datetime.now().isoformat()
}

config_file = test_dir / "config.json"
with open(config_file, 'w') as f:
    json.dump(config, f, indent=4)

print(f"✅ Config created: {config_file}")

# Create state.json with fake OPEN position
state = {
    "client_id": client_id,
    "client_code": "FINS-RITE8327",
    "position_open": True,
    "entry_combined_premium": 325.50,
    "realized_mtm": 0.0,
    "current_mtm": 1250.0,
    "entry_time": datetime.now().isoformat(),
    "last_price": 25850.0,
    "current_expiry": "29JAN25",
    "buy_ce_strike": 25850,
    "buy_pe_strike": 25950,
    "short_ce_strike": 26000,
    "short_pe_strike": 25750,
    "buy_ce_premium": 120.25,
    "buy_pe_premium": 130.75,
    "sell_ce_premium": 75.50,
    "sell_pe_premium": 80.25,
    "entry_lock_until": None,
    "manual_exit": False,
    "stale_count": 0,
    "last_good_fut": 25850.0,
    "last_good_time": time.time(),
    "last_mtm_update": datetime.now().isoformat(),
    "current_nifty_ltp": 25875.0,
    "realized_pnl": 0.0,
    "total_trades": 0,
    "winning_trades": 0,
    "last_action": "Test Entry",
    "last_action_time": datetime.now().isoformat(),
    "created_at": datetime.now().isoformat(),
    "updated_at": datetime.now().isoformat()
}

state_file = test_dir / "state.json"
with open(state_file, 'w') as f:
    json.dump(state, f, indent=4)

print(f"✅ State created with OPEN position: {state_file}")
print("\n📊 POSITION DETAILS:")
print(f"• NIFTY: ₹{state['current_nifty_ltp']:,.0f}")
print(f"• MTM: ₹{state['current_mtm']:+,.0f}")
print(f"• Strikes: {state['buy_ce_strike']}CE/{state['buy_pe_strike']}PE")
print(f"• Expiry: {state['current_expiry']}")
print(f"• Premium: ₹{state['entry_combined_premium']:.2f}")

print("\n✅ Now refresh your dashboard - Position should show!")
print("📍 Location:", test_dir)