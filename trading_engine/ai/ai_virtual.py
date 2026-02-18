#!/usr/bin/env python3
"""
AI VIRTUAL - Simplified AI for virtual trading
No SEBI compliance, no MongoDB dependencies
"""

import logging
import json
import os
from datetime import datetime
from threading import Lock

LOG = logging.getLogger(__name__)

# ====================== MONTHLY PNL TRACKING ======================
def update_virtual_monthly_pnl(pnl_amount: float):
    """Virtual trades ka monthly PnL track karein"""
    try:
        month_key = datetime.now().strftime("%Y-%m")
        file_path = "virtual_monthly_pnl.json"

        if not os.path.exists(file_path):
            with open(file_path, "w") as f:
                json.dump({month_key: 0.0}, f, indent=4)

        with open(file_path, "r") as f:
            data = json.load(f)

        data[month_key] = round(float(data.get(month_key, 0.0) + pnl_amount), 2)

        with open(file_path, "w") as f:
            json.dump(data, f, indent=4)

        LOG.info(f"VIRTUAL MONTHLY PNL → {month_key}: ₹{data[month_key]:,.2f}")

    except Exception as e:
        LOG.error(f"Virtual monthly PnL update failed: {e}")

# ====================== CONFIDENCE STATE ======================
class VirtualConfidence:
    """Simple confidence tracking for virtual trading"""

    def __init__(self, file="virtual_confidence.json"):
        self.file = file
        self.value = 0.5
        self.load()

    def load(self):
        """Load confidence from file"""
        if os.path.exists(self.file):
            try:
                with open(self.file, "r") as f:
                    data = json.load(f)
                    self.value = float(data.get("confidence", 0.5))
            except:
                self.value = 0.5
        self.save()

    def update(self, pnl: float):
        """Update confidence based on P&L"""
        if pnl > 0:
            self.value = min(1.0, self.value + 0.08)
        else:
            self.value = max(0.0, self.value - 0.12)
        self.save()

    def get(self) -> float:
        """Get current confidence"""
        return round(self.value, 3)

    def save(self):
        """Save confidence to file"""
        data = {
            "confidence": self.value,
            "last_update": datetime.now().isoformat()
        }
        try:
            with open(self.file, "w") as f:
                json.dump(data, f, indent=2)
        except:
            pass

# ====================== REWARD MEMORY ======================
class VirtualRewardMemory:
    """Simple reward tracking for virtual trading"""

    def __init__(self, max_items=40, file="virtual_rewards.json"):
        self.max_items = max_items
        self.file = file
        self.rewards = []
        self.load()

    def add(self, pnl: float):
        """Add trade result to memory"""
        self.rewards.append({
            "pnl": pnl,
            "time": datetime.now().isoformat()
        })
        if len(self.rewards) > self.max_items:
            self.rewards.pop(0)
        self.save()

    def win_rate(self) -> float:
        """Calculate win rate"""
        if not self.rewards:
            return 0.5
        wins = sum(1 for r in self.rewards if r["pnl"] > 0)
        return wins / len(self.rewards)

    def avg_pnl(self) -> float:
        """Calculate average P&L"""
        if not self.rewards:
            return 0.0
        return sum(r["pnl"] for r in self.rewards) / len(self.rewards)

    def load(self):
        """Load rewards from file"""
        if os.path.exists(self.file):
            try:
                with open(self.file, "r") as f:
                    self.rewards = json.load(f)
            except:
                self.rewards = []

    def save(self):
        """Save rewards to file"""
        try:
            with open(self.file, "w") as f:
                json.dump(self.rewards, f, indent=2)
        except:
            pass

# ====================== NEURO AI ENGINE ======================
class VirtualNeuroAI:
    """Simple AI engine for virtual trading"""

    def __init__(self, memory_file="virtual_memory.json"):
        self.memory_file = memory_file
        self.memory = []
        self.load()

    def detect_iv_spike(self, iv_now: float, iv_prev: float, threshold=1.15) -> bool:
        """Detect IV spike (same as master bot)"""
        if iv_prev == 0:
            return False
        spike_ratio = iv_now / iv_prev
        return spike_ratio > threshold

    def update_memory(self, pnl: float):
        """Update AI memory"""
        self.memory.append({
            "pnl": pnl,
            "timestamp": datetime.now().isoformat()
        })
        if len(self.memory) > 100:
            self.memory.pop(0)
        self.save()

    def regime_strength(self) -> float:
        """Calculate regime strength"""
        if len(self.memory) < 5:
            return 0.5

        recent = self.memory[-5:]
        avg = sum(m["pnl"] for m in recent) / len(recent)

        if avg > 0:
            return min(1.0, 0.5 + (avg / 20000))
        else:
            return max(0.0, 0.5 - (abs(avg) / 20000))

    def load(self):
        """Load memory from file"""
        if os.path.exists(self.memory_file):
            try:
                with open(self.memory_file, "r") as f:
                    self.memory = json.load(f)
            except:
                self.memory = []

    def save(self):
        """Save memory to file"""
        try:
            with open(self.memory_file, "w") as f:
                json.dump(self.memory, f, indent=2)
        except:
            pass

# ====================== MAIN AI CLASS ======================
class AIVirtual:
    """Main AI class for virtual trading"""

    def __init__(self):
        self.engine = VirtualNeuroAI()
        self.conf = VirtualConfidence()
        self.rewards = VirtualRewardMemory()
        self.last_updated = None

        LOG.info("AIVirtual initialized for virtual trading")

    def update_after_trade(self, pnl: float, trade_details=None):
        """
        Update AI after virtual trade
        trade_details is optional for compatibility
        """
        try:
            # Update AI components
            self.engine.update_memory(pnl)
            self.conf.update(pnl)
            self.rewards.add(pnl)
            self.last_updated = datetime.utcnow()

            # Update monthly PnL
            update_virtual_monthly_pnl(pnl)

            # Log learning
            LOG.info(
                f"VIRTUAL AI LEARNT → PnL: ₹{pnl:,.0f} | "
                f"Conf: {self.confidence():.3f} | "
                f"WinRate: {self.get_win_rate():.1%} | "
                f"AvgPnL: ₹{self.get_avg_pnl():,.0f}"
            )

        except Exception as e:
            LOG.exception("AIVirtual update error: %s", e)

    def allow_entry(self, iv_now: float, iv_prev: float, noise: float, threshold_noise=0.0018) -> bool:
        """
        Entry decision for virtual trading
        Same logic as master bot but simplified
        """
        try:
            # 1. Check IV spike
            if self.engine.detect_iv_spike(iv_now, iv_prev):
                LOG.info(f"VIRTUAL AI BLOCK → IV spike {iv_prev:.1f} → {iv_now:.1f}")
                return False

            # 2. Get metrics
            conf = self.confidence()
            winrate = self.get_win_rate()
            avg_pnl = self.get_avg_pnl()

            # 3. Calculate dynamic threshold (same as master bot)
            base = threshold_noise
            multiplier = (
                0.70 +
                0.40 * conf +
                0.30 * winrate +
                (0.25 if avg_pnl > 15000 else 0)
            )
            dynamic_threshold = base * multiplier

            # 4. Decision
            decision = noise < dynamic_threshold

            LOG.info(
                f"VIRTUAL AI DECISION → "
                f"IV:{iv_now:.1f} | Noise:{noise*10000:.1f}bps | "
                f"Conf:{conf:.2f} WinRate:{winrate:.1%} | "
                f"Threshold:{dynamic_threshold*10000:.1f}bps → "
                f"{'ALLOW' if decision else 'BLOCK'}"
            )

            return decision

        except Exception as e:
            LOG.exception("AIVirtual allow_entry error: %s", e)
            return True  # Default allow if error

    def allow_reentry(self, iv_now: float, iv_prev: float, noise: float, threshold_noise=0.0018) -> bool:
        """Re-entry decision (same as entry)"""
        return self.allow_entry(iv_now, iv_prev, noise, threshold_noise)

    # ==================== UTILITY METHODS ====================

    def confidence(self) -> float:
        """Get confidence score"""
        try:
            return float(self.conf.get())
        except:
            return 0.5

    def regime_strength(self) -> float:
        """Get regime strength"""
        try:
            return float(self.engine.regime_strength())
        except:
            return 0.5

    def get_avg_pnl(self) -> float:
        """Get average P&L"""
        try:
            return float(self.rewards.avg_pnl())
        except:
            return 0.0

    def get_win_rate(self) -> float:
        """Get win rate"""
        try:
            return float(self.rewards.win_rate())
        except:
            return 0.5

    def summary(self) -> dict:
        """Get AI summary"""
        return {
            "confidence": round(self.confidence(), 3),
            "win_rate": round(self.get_win_rate(), 3),
            "avg_pnl": round(self.get_avg_pnl(), 0),
            "regime_strength": round(self.regime_strength(), 3),
            "last_updated": self.last_updated.strftime("%Y-%m-%d %H:%M") if self.last_updated else None,
            "type": "virtual"
        }

# ====================== TEST FUNCTION ======================
def test_ai_virtual():
    """Test the virtual AI"""
    import sys

    logging.basicConfig(level=logging.INFO)

    print("🧪 Testing AIVirtual...")
    print("=" * 50)

    ai = AIVirtual()

    # Test 1: Initial state
    print("1. Initial state:")
    print(f"   Confidence: {ai.confidence():.3f}")
    print(f"   Win Rate: {ai.get_win_rate():.1%}")
    print(f"   Avg P&L: ₹{ai.get_avg_pnl():,.0f}")

    # Test 2: Learn from trades
    print("\n2. Learning from trades:")
    test_trades = [1500, -800, 2200, 500, -1200]
    for pnl in test_trades:
        ai.update_after_trade(pnl)

    # Test 3: Entry decisions
    print("\n3. Entry decisions:")
    test_cases = [
        (14.5, 14.0, 0.0010, "Low noise"),
        (16.0, 14.0, 0.0020, "High noise"),
        (20.0, 14.0, 0.0005, "IV spike"),
    ]

    for iv_now, iv_prev, noise, desc in test_cases:
        decision = ai.allow_entry(iv_now, iv_prev, noise)
        print(f"   {desc}: IV {iv_prev:.1f}→{iv_now:.1f}, Noise {noise*10000:.1f}bps → {'ALLOW' if decision else 'BLOCK'}")

    # Test 4: Summary
    print("\n4. Final summary:")
    summary = ai.summary()
    for key, value in summary.items():
        print(f"   {key}: {value}")

    print("\n✅ AIVirtual test completed")
    return True

if __name__ == "__main__":
    test_ai_virtual()