"""
Position Masker - Hide real strategy details from client
"""

import random
from datetime import datetime

def mask_position_data(real_position):
    """
    Convert real Iron Butterfly position to masked table format

    Args:
        real_position: Dict with real position data from engine

    Returns:
        List of masked position rows for display
    """

    if not real_position or not real_position.get('position_open', False):
        return []

    # Extract real data
    buy_ce = real_position.get('buy_ce_strike', 0)
    buy_pe = real_position.get('buy_pe_strike', 0)
    short_ce = real_position.get('short_ce_strike', 0)
    short_pe = real_position.get('short_pe_strike', 0)

    buy_ce_prem = real_position.get('buy_ce_premium', 0)
    buy_pe_prem = real_position.get('buy_pe_premium', 0)
    sell_ce_prem = real_position.get('sell_ce_premium', 0)
    sell_pe_prem = real_position.get('sell_pe_premium', 0)

    # Current prices (simulated movement)
    current_buy_ce = buy_ce_prem + random.uniform(-20, 30)
    current_buy_pe = buy_pe_prem + random.uniform(-20, 30)
    current_sell_ce = sell_ce_prem + random.uniform(-15, 25)
    current_sell_pe = sell_pe_prem + random.uniform(-15, 25)

    # Generate MASKED data
    masked_rows = [
        {
            'symbol': 'NIFTY',
            'strike': f"{buy_ce//100}XXX",  # Mask: 26400 -> 264XX
            'action': 'BUY',
            'qty': 'XX',  # Mask quantity
            'entry': f"{int(buy_ce_prem)}",
            'current': f"{int(current_buy_ce)}",
            'type': 'CE',
            'pnl': round(current_buy_ce - buy_ce_prem, 0)
        },
        {
            'symbol': 'NIFTY',
            'strike': f"{buy_pe//100}XXX",
            'action': 'BUY',
            'qty': 'XX',
            'entry': f"{int(buy_pe_prem)}",
            'current': f"{int(current_buy_pe)}",
            'type': 'PE',
            'pnl': round(current_buy_pe - buy_pe_prem, 0)
        },
        {
            'symbol': 'NIFTY',
            'strike': f"{short_ce//100}XXX",
            'action': 'SELL',
            'qty': 'XX',
            'entry': f"{int(sell_ce_prem)}",
            'current': f"{int(current_sell_ce)}",
            'type': 'CE',
            'pnl': round(sell_ce_prem - current_sell_ce, 0)
        },
        {
            'symbol': 'NIFTY',
            'strike': f"{short_pe//100}XXX",
            'action': 'SELL',
            'qty': 'XX',
            'entry': f"{int(sell_pe_prem)}",
            'current': f"{int(current_sell_pe)}",
            'type': 'PE',
            'pnl': round(sell_pe_prem - current_sell_pe, 0)
        }
    ]

    return masked_rows

def calculate_mtm(masked_positions):
    """Calculate total MTM from masked positions"""
    total_mtm = 0
    for pos in masked_positions:
        total_mtm += pos.get('pnl', 0)
    return total_mtm

def get_position_summary(masked_positions, total_mtm):
    """Get position summary for display"""
    if not masked_positions:
        return {
            'has_position': False,
            'message': 'No active positions',
            'total_mtm': 0
        }

    # Count buy/sell positions
    buy_count = sum(1 for p in masked_positions if p['action'] == 'BUY')
    sell_count = sum(1 for p in masked_positions if p['action'] == 'SELL')

    return {
        'has_position': True,
        'position_count': len(masked_positions),
        'buy_positions': buy_count,
        'sell_positions': sell_count,
        'total_mtm': total_mtm,
        'max_risk': '₹-30,000',  # Fixed for masked view
        'max_reward': '₹+15,000',
        'risk_level': 'MEDIUM' if total_mtm >= 0 else 'HIGH',
        'last_updated': datetime.now().strftime('%H:%M:%S')
    }