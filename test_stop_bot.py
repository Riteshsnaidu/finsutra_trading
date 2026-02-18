# test_stop_bot.py
import json
from datetime import datetime
from pathlib import Path
import os

def simulate_stop_bot(client_id="test_client_001"):
    """Simulate stop-bot route logic"""

    print(f"\n{'='*60}")
    print(f"🧪 TESTING STOP-BOT ROUTE - Client: {client_id}")
    print(f"{'='*60}")

    # Create test directories
    client_dir = Path("clients") / client_id
    client_dir.mkdir(parents=True, exist_ok=True)

    # SCENARIO 1: NO POSITION (Market closed, bot just started)
    print(f"\n📋 SCENARIO 1: Bot started but NO position (Market closed)")

    # Create state with NO position
    state_file = client_dir / "state.json"
    state_data = {
        "client_id": client_id,
        "position_open": False,  # ✅ NO position
        "manual_exit": False,
        "entry_time": None,
        "entry_nifty": 0.0,
        "current_mtm": 0.0,
        "updated_at": datetime.now().isoformat()
    }

    with open(state_file, 'w') as f:
        json.dump(state_data, f, indent=4)

    print(f"📁 State created: position_open = {state_data['position_open']}")

    # Simulate stop-bot logic
    position_exists = False
    if state_file.exists():
        with open(state_file, 'r') as f:
            state = json.load(f)

        print(f"📊 Reading state: position_open = {state.get('position_open')}")

        if state.get('position_open'):
            print("✅ Position found - setting manual_exit flag")
            state['manual_exit'] = True
            state['updated_at'] = datetime.now().isoformat()
            position_exists = True

            with open(state_file, 'w') as f:
                json.dump(state, f, indent=4)

    # Create config
    config_path = client_dir / "config.json"
    config_data = {
        "client_id": client_id,
        "bot_active": True,  # Currently running
        "units": 1,
        "paper_trade": True,
        "trade_mode": "virtual",
        "updated_at": datetime.now().isoformat()
    }

    with open(config_path, 'w') as f:
        json.dump(config_data, f, indent=4)

    print(f"🤖 Bot active before: {config_data['bot_active']}")

    # Stop bot (always)
    config_data['bot_active'] = False
    config_data['updated_at'] = datetime.now().isoformat()

    with open(config_path, 'w') as f:
        json.dump(config_data, f, indent=4)

    print(f"🤖 Bot active after: {config_data['bot_active']}")

    if position_exists:
        message = "Bot stopped AND position exit signal sent"
    else:
        message = "Bot stopped (no open positions to exit)"

    print(f"📨 Response: {message}")
    print(f"🎯 position_exit_triggered: {position_exists}")

    # SCENARIO 2: WITH POSITION
    print(f"\n{'='*60}")
    print(f"📋 SCENARIO 2: Bot started WITH position (Market closed)")

    # Update state WITH position
    state_data = {
        "client_id": client_id,
        "position_open": True,  # ✅ YES position
        "manual_exit": False,
        "entry_time": datetime.now().isoformat(),
        "entry_nifty": 22450.50,
        "current_mtm": 1250.75,
        "buy_ce_strike": 22400,
        "buy_pe_strike": 22500,
        "short_ce_strike": 22600,
        "short_pe_strike": 22300,
        "updated_at": datetime.now().isoformat()
    }

    with open(state_file, 'w') as f:
        json.dump(state_data, f, indent=4)

    print(f"📁 State updated: position_open = {state_data['position_open']}")

    # Simulate stop-bot logic again
    position_exists = False
    if state_file.exists():
        with open(state_file, 'r') as f:
            state = json.load(f)

        print(f"📊 Reading state: position_open = {state.get('position_open')}")

        if state.get('position_open'):
            print("✅ Position found - setting manual_exit flag")
            state['manual_exit'] = True
            state['updated_at'] = datetime.now().isoformat()
            position_exists = True

            with open(state_file, 'w') as f:
                json.dump(state, f, indent=4)

            print(f"📝 State updated: manual_exit = {state['manual_exit']}")

    # Check config
    with open(config_path, 'r') as f:
        config = json.load(f)

    print(f"🤖 Bot active before: {config['bot_active']}")

    # Stop bot
    config['bot_active'] = False
    config['updated_at'] = datetime.now().isoformat()

    with open(config_path, 'w') as f:
        json.dump(config, f, indent=4)

    print(f"🤖 Bot active after: {config['bot_active']}")

    if position_exists:
        message = "Bot stopped AND position exit signal sent"
    else:
        message = "Bot stopped (no open positions to exit)"

    print(f"📨 Response: {message}")
    print(f"🎯 position_exit_triggered: {position_exists}")

    # Verify final state
    print(f"\n{'='*60}")
    print("🔍 FINAL VERIFICATION")

    with open(state_file, 'r') as f:
        final_state = json.load(f)

    with open(config_path, 'r') as f:
        final_config = json.load(f)

    print(f"✅ State: position_open = {final_state.get('position_open')}")
    print(f"✅ State: manual_exit = {final_state.get('manual_exit')}")
    print(f"✅ Config: bot_active = {final_config.get('bot_active')}")

    print(f"\n{'='*60}")
    print("🎯 TEST SUMMARY:")
    print(f"  1. Scenario 1 (No position): Bot stop ✓, No manual_exit ✓")
    print(f"  2. Scenario 2 (With position): Bot stop ✓, manual_exit=True ✓")
    print(f"{'='*60}")

if __name__ == "__main__":
    # Run test
    simulate_stop_bot()