#!/usr/bin/env python3
"""
VIRTUAL POSITIONS MANAGER - FINAL FIXED VERSION
Permanent fix for get_client() returning reference
"""

import json
import random
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
import threading

class VirtualPositionManager:
    """Virtual Position Manager - FINAL FIXED VERSION"""
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        """PROPER Singleton pattern"""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialize()
        return cls._instance
    
    def _initialize(self):
        """Initialize instance (called only once)"""
        self.positions = {}
        self.trade_history = {}
        print("🎯 VirtualPositionManager: FINAL FIXED VERSION")
    
    # ====================== FIXED METHODS ======================
    
    def get_client(self, client_code: str) -> Optional[Dict]:
        """✅ FIXED: Return REFERENCE to client dict, not copy"""
        with self._lock:
            if client_code not in self.positions:
                self._create_default_client(client_code)
            # ✅ RETURN ACTUAL DICTIONARY REFERENCE
            return self.positions[client_code]
    
    def _create_default_client(self, client_code: str):
        """Create default client structure"""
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
            },
            "status": "idle",
            "created_at": datetime.now().isoformat(),
            "last_updated": datetime.now().isoformat()
        }
    
    def set_bot_active(self, client_code: str, active: bool = True) -> bool:
        """Activate/deactivate bot"""
        with self._lock:
            client = self.get_client(client_code)
            if not client:
                return False
            
            client["bot_active"] = active
            client["last_updated"] = datetime.now().isoformat()
            
            status = "ACTIVATED" if active else "DEACTIVATED"
            print(f"🤖 [{client_code}] Bot {status}")
            return True
    
    def get_all_active_clients(self) -> List[str]:
        """Get all active clients"""
        with self._lock:
            active_clients = []
            for code, client in self.positions.items():
                if client.get("bot_active", False):
                    # Skip cooling clients
                    cooling_until = client.get("cooling_until")
                    if cooling_until:
                        try:
                            cool_time = datetime.fromisoformat(cooling_until)
                            if datetime.now() < cool_time:
                                continue
                        except:
                            pass
                    active_clients.append(code)
            return active_clients
    
    # ====================== POSITION MANAGEMENT ======================
    
    def open_position(self, client_code: str, position_data: Dict) -> bool:
        """Open new position"""
        with self._lock:
            client = self.get_client(client_code)
            if not client:
                return False
            
            client["position_open"] = True
            client["position_state"].update({
                "position_open": True,
                "entry_nifty": position_data.get("entry_nifty", 0.0),
                "entry_time": datetime.now().isoformat(),
                "current_pnl": 0.0,
                "units": position_data.get("units", 2),
                "margin_used": position_data.get("margin_used", 0.0),
                "buy_ce_strike": position_data.get("buy_ce_strike", 0),
                "buy_pe_strike": position_data.get("buy_pe_strike", 0),
                "sell_ce_strike": position_data.get("sell_ce_strike", 0),
                "sell_pe_strike": position_data.get("sell_pe_strike", 0)
            })
            return True
    
    def close_position(self, client_code: str, exit_data: Dict, is_manual: bool = False) -> bool:
        """Close position"""
        with self._lock:
            client = self.get_client(client_code)
            if not client:
                return False
            
            pnl = exit_data.get("pnl", 0.0)
            client["total_pnl"] += pnl
            client["trade_count"] += 1
            client["position_open"] = False
            client["position_state"].update({
                "position_open": False,
                "entry_nifty": 0.0,
                "entry_time": None,
                "current_pnl": 0.0,
                "margin_used": 0.0
            })
            
            if is_manual:
                cooling_until = datetime.now() + timedelta(minutes=30)
                client["cooling_until"] = cooling_until.isoformat()
            
            return True
    
    def update_position_pnl(self, client_code: str, current_pnl: float) -> bool:
        """Update current P&L"""
        with self._lock:
            client = self.get_client(client_code)
            if not client or not client["position_open"]:
                return False
            
            client["position_state"]["current_pnl"] = current_pnl
            return True
    
    # ====================== OTHER METHODS ======================
    
    def get_client_display_data(self, client_code: str) -> Dict:
        """Get formatted data for Flask frontend"""
        client = self.get_client(client_code)
        if not client:
            return {}
        
        # Check cooling
        cooling_active = False
        cooling_remaining = 0
        if client.get("cooling_until"):
            try:
                cool_time = datetime.fromisoformat(client["cooling_until"])
                if datetime.now() < cool_time:
                    cooling_active = True
                    cooling_remaining = (cool_time - datetime.now()).seconds // 60
            except:
                pass
        
        return {
            "client_code": client_code,
            "virtual_balance": client["virtual_balance"],
            "total_pnl": client["total_pnl"],
            "trade_count": client["trade_count"],
            "bot_active": client.get("bot_active", False),
            "position": {
                "open": client["position_open"],
                "entry_price": client["position_state"].get("entry_nifty", 0.0),
                "entry_time": client["position_state"].get("entry_time"),
                "current_pnl": client["position_state"].get("current_pnl", 0.0),
                "units": client["position_state"].get("units", 2),
                "strikes": {
                    "buy_ce": client["position_state"].get("buy_ce_strike", 0),
                    "buy_pe": client["position_state"].get("buy_pe_strike", 0),
                    "sell_ce": client["position_state"].get("sell_ce_strike", 0),
                    "sell_pe": client["position_state"].get("sell_pe_strike", 0)
                }
            },
            "cooling": {
                "active": cooling_active,
                "remaining_minutes": cooling_remaining,
                "until": client.get("cooling_until")
            },
            "status": "active" if client["position_open"] else "idle"
        }
    
    def get_all_clients_status(self) -> List[Dict]:
        """Get status of all clients"""
        with self._lock:
            status_list = []
            for code in self.positions:
                status_list.append(self.get_client_display_data(code))
            return status_list
    
    # Legacy methods for compatibility
    def mask_position(self, position):
        return position
    
    def mask_trade(self, trade):
        return trade
    
    def mask_pnl(self, pnl, client_code):
        return round(pnl, 2)
    
    def get_masked_positions(self, client_code):
        client = self.get_client(client_code)
        if not client or not client["position_open"]:
            return []
        
        # Dummy positions for display
        return [
            {
                'display_id': f"POS_{client_code}_1",
                'display_symbol': f"NIFTY TEST CE",
                'display_action': 'BUY',
                'display_qty': 'X',
                'entry_price': 100.0,
                'current_price': 105.0,
                'pnl': 5.0,
                'leg_number': 1,
                'status': 'ACTIVE'
            }
        ]
    
    def update_units(self, client_code, units):
        with self._lock:
            client = self.get_client(client_code)
            if client:
                client["position_state"]["units"] = units
                return True
            return False

# Global instance
virtual_position_manager = VirtualPositionManager()
vpm = virtual_position_manager

print("✅ Database Manager: FINAL FIX APPLIED")
