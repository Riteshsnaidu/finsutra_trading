# =====================================================
# AI MASTER CONTROLLER v2.0 - MongoDB Edition
# Main orchestrator integrating all AI components
# January 2026
# =====================================================

import logging
from datetime import datetime
from threading import Lock
import json
import os
from typing import Optional, Dict, Any, List
import numpy as np

# Import other modules
try:
    from neuro_ai_engine import NeuroAIEngine
    from global_ai_manager import GlobalAIManager
    from confidence_tracker import ConfidenceTracker
    from reward_memory_db import RewardMemory
except ImportError:
    print("⚠️ Warning: Some modules not found. Using fallbacks.")
    NeuroAIEngine = None
    GlobalAIManager = None
    ConfidenceTracker = None
    RewardMemory = None

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
LOG = logging.getLogger(__name__)

# Global instances
_global_ai = None
_global_manager = None
_lock = Lock()

# =====================================================
# 1. CONFIDENCE TRACKER (MongoDB Enhanced)
# =====================================================
class ConfidenceTracker:
    """Enhanced confidence tracker with MongoDB"""

    def __init__(self, mongo_uri: str = None):
        self.file_path = "data/confidence_state.json"
        self.lock = Lock()
        self.value = 0.5
        self.last_update = None
        self.mongo_uri = mongo_uri
        self.mongo_connected = False

        self.load()

    def load(self):
        """Load confidence from MongoDB or file"""
        # Try MongoDB if URI provided
        if self.mongo_uri and self._check_mongo():
            try:
                from pymongo import MongoClient
                client = MongoClient(self.mongo_uri, serverSelectionTimeoutMS=3000)
                db = client["ai_controller_db"]
                doc = db.confidence.find_one({"type": "master"})
                if doc:
                    self.value = float(doc.get("confidence", 0.5))
                    self.last_update = doc.get("last_update")
                    self.mongo_connected = True
                    LOG.info("✅ Confidence loaded from MongoDB")
                    return
            except:
                pass

        # Fallback to local file
        try:
            os.makedirs("data", exist_ok=True)
            if os.path.exists(self.file_path):
                with open(self.file_path, "r") as f:
                    data = json.load(f)
                    self.value = float(data.get("confidence", 0.5))
                    self.last_update = data.get("last_update")
                LOG.info("✅ Confidence loaded from file")
            else:
                self.save()
        except Exception as e:
            LOG.error(f"Confidence load error: {e}")
            self.value = 0.5

    def _check_mongo(self) -> bool:
        """Check MongoDB availability"""
        try:
            from pymongo import MongoClient
            client = MongoClient(self.mongo_uri, serverSelectionTimeoutMS=2000)
            client.admin.command('ping')
            return True
        except:
            return False

    def save(self):
        """Save confidence to MongoDB and file"""
        with self.lock:
            self.last_update = datetime.now().isoformat()

            # Save to MongoDB if available
            if self.mongo_connected:
                try:
                    from pymongo import MongoClient
                    client = MongoClient(self.mongo_uri)
                    db = client["ai_controller_db"]
                    db.confidence.update_one(
                        {"type": "master"},
                        {"$set": {
                            "confidence": self.value,
                            "last_update": self.last_update
                        }},
                        upsert=True
                    )
                except:
                    self.mongo_connected = False

            # Always save to file
            try:
                data = {
                    "confidence": self.value,
                    "last_update": self.last_update
                }
                with open(self.file_path, "w") as f:
                    json.dump(data, f, indent=2)
            except:
                pass

    def update(self, pnl: float, volatility: float = 1.0):
        """Update confidence with advanced logic"""
        with self.lock:
            base_change = 0.04 if pnl > 0 else -0.06

            # Volatility adjustment
            volatility_factor = max(0.5, min(1.5, 1.0 / volatility))
            base_change *= volatility_factor

            # Large wins/losses have stronger impact
            if abs(pnl) > 20000:
                base_change *= 1.5

            self.value = max(0.1, min(1.0, self.value + base_change))
            self.save()

            LOG.debug(f"Confidence updated: {self.value:.3f} (Δ: {base_change:.3f})")

    def get(self) -> float:
        with self.lock:
            return round(self.value, 3)

# =====================================================
# 2. REWARD MEMORY (MongoDB Enhanced)
# =====================================================
class RewardMemory:
    """Enhanced reward memory with MongoDB"""

    def __init__(self, mongo_uri: str = None, max_items: int = 50):
        self.max_items = max_items
        self.file_path = "data/reward_memory.json"
        self.lock = Lock()
        self.rewards: List[Dict] = []
        self.mongo_uri = mongo_uri
        self.mongo_connected = False

        self.load()

    def load(self):
        """Load rewards from MongoDB or file"""
        # Try MongoDB if URI provided
        if self.mongo_uri and self._check_mongo():
            try:
                from pymongo import MongoClient
                client = MongoClient(self.mongo_uri, serverSelectionTimeoutMS=3000)
                db = client["ai_controller_db"]

                # Get recent trades
                cursor = db.trade_memory.find().sort("timestamp", -1).limit(self.max_items)
                self.rewards = []
                for doc in cursor:
                    self.rewards.append({
                        "pnl": doc.get("pnl", 0),
                        "time": doc.get("timestamp"),
                        "action": doc.get("action", "UNKNOWN"),
                        "client_id": doc.get("client_id", "unknown")
                    })

                if self.rewards:
                    self.mongo_connected = True
                    LOG.info(f"✅ Loaded {len(self.rewards)} rewards from MongoDB")
                    return
            except:
                pass

        # Fallback to local file
        try:
            if os.path.exists(self.file_path):
                with open(self.file_path, "r") as f:
                    self.rewards = json.load(f)[-self.max_items:]
                LOG.info(f"✅ Loaded {len(self.rewards)} rewards from file")
        except:
            self.rewards = []

    def _check_mongo(self) -> bool:
        """Check MongoDB availability"""
        try:
            from pymongo import MongoClient
            client = MongoClient(self.mongo_uri, serverSelectionTimeoutMS=2000)
            client.admin.command('ping')
            return True
        except:
            return False

    def add(self, pnl: float, action: str = "UNKNOWN", client_id: str = None):
        """Add new reward with MongoDB support"""
        with self.lock:
            reward_entry = {
                "pnl": pnl,
                "time": datetime.now().isoformat(),
                "action": action,
                "client_id": client_id or "unknown"
            }

            self.rewards.append(reward_entry)

            # Keep only max items
            if len(self.rewards) > self.max_items:
                self.rewards = self.rewards[-self.max_items:]

            # Save to MongoDB if available
            if self.mongo_connected:
                try:
                    from pymongo import MongoClient
                    client = MongoClient(self.mongo_uri)
                    db = client["ai_controller_db"]
                    db.trade_memory.insert_one(reward_entry)

                    # Also trim old entries in MongoDB
                    count = db.trade_memory.count_documents({})
                    if count > self.max_items * 2:
                        oldest = db.trade_memory.find().sort("timestamp", 1).limit(count - self.max_items)
                        ids_to_delete = [doc["_id"] for doc in oldest]
                        db.trade_memory.delete_many({"_id": {"$in": ids_to_delete}})
                except:
                    self.mongo_connected = False

            # Save to local file
            self.save()

    def save(self):
        """Save rewards to local file"""
        try:
            os.makedirs("data", exist_ok=True)
            with open(self.file_path, "w") as f:
                json.dump(self.rewards, f, indent=2)
        except:
            pass

    def win_rate(self, lookback: int = 20) -> float:
        """Calculate win rate for recent trades"""
        with self.lock:
            if not self.rewards:
                return 0.5

            recent = self.rewards[-lookback:] if len(self.rewards) > lookback else self.rewards
            if not recent:
                return 0.5

            wins = sum(1 for r in recent if r["pnl"] > 0)
            return wins / len(recent)

    def avg_pnl(self, lookback: int = 20) -> float:
        """Calculate average PnL for recent trades"""
        with self.lock:
            if not self.rewards:
                return 0.0

            recent = self.rewards[-lookback:] if len(self.rewards) > lookback else self.rewards
            if not recent:
                return 0.0

            return sum(r["pnl"] for r in recent) / len(recent)

    def streak(self) -> Dict[str, int]:
        """Get current win/loss streak"""
        with self.lock:
            if not self.rewards:
                return {"type": "none", "count": 0}

            current_type = None
            count = 0

            for reward in reversed(self.rewards):
                reward_type = "win" if reward["pnl"] > 0 else "loss"

                if current_type is None:
                    current_type = reward_type
                    count = 1
                elif reward_type == current_type:
                    count += 1
                else:
                    break

            return {"type": current_type, "count": count}

# =====================================================
# 3. PNL TRACKER (MongoDB Enhanced)
# =====================================================
class PNLTracker:
    """Enhanced PnL tracker with MongoDB"""

    def __init__(self, mongo_uri: str = None):
        self.mongo_uri = mongo_uri
        self.monthly_file = "data/monthly_pnl.json"
        self.daily_file = "data/daily_pnl.json"
        self.mongo_connected = False

        self.ensure_directories()
        self._init_mongo()

    def _init_mongo(self):
        """Initialize MongoDB connection"""
        if not self.mongo_uri:
            return

        try:
            from pymongo import MongoClient
            client = MongoClient(self.mongo_uri, serverSelectionTimeoutMS=3000)
            client.admin.command('ping')
            self.db = client["pnl_tracking_db"]
            self.mongo_connected = True
            LOG.info("✅ PnL Tracker MongoDB Connected")
        except:
            self.mongo_connected = False

    def ensure_directories(self):
        os.makedirs("data", exist_ok=True)

    def update_pnl(self, pnl: float, client_id: Optional[str] = None) -> Dict[str, Any]:
        """Update PnL records in MongoDB and local files"""
        results = {}

        # Current date keys
        month_key = datetime.now().strftime("%Y-%m")
        day_key = datetime.now().strftime("%Y-%m-%d")

        # Update MongoDB if available
        if self.mongo_connected:
            try:
                # Update monthly
                self.db.monthly_pnl.update_one(
                    {"month": month_key},
                    {"$inc": {"total": pnl, "trades": 1}},
                    upsert=True
                )

                # Update daily
                self.db.daily_pnl.update_one(
                    {"day": day_key},
                    {"$inc": {"total": pnl, "trades": 1}},
                    upsert=True
                )

                # Update client if provided
                if client_id:
                    self.db.client_pnl.update_one(
                        {"client_id": client_id, "month": month_key},
                        {"$inc": {"total": pnl, "trades": 1}},
                        upsert=True
                    )

                results["mongo_updated"] = True
            except Exception as e:
                LOG.error(f"PnL MongoDB update error: {e}")
                results["mongo_updated"] = False

        # Always update local files
        results["monthly"] = self._update_json_pnl(self.monthly_file, month_key, pnl)
        results["daily"] = self._update_json_pnl(self.daily_file, day_key, pnl)

        if client_id:
            client_file = f"data/client_{client_id}_pnl.json"
            results["client"] = self._update_json_pnl(client_file, month_key, pnl)

        return results

    def _update_json_pnl(self, filepath: str, key: str, pnl: float) -> float:
        """Update JSON file with PnL"""
        try:
            if os.path.exists(filepath):
                with open(filepath, 'r') as f:
                    data = json.load(f)
            else:
                data = {}

            current = data.get(key, 0.0)
            updated = round(float(current) + pnl, 2)
            data[key] = updated

            with open(filepath, 'w') as f:
                json.dump(data, f, indent=4)

            return updated
        except Exception as e:
            LOG.error(f"[PNL Update ERROR] {filepath}: {e}")
            return 0.0

# =====================================================
# 4. MAIN AI MASTER CONTROLLER
# =====================================================
class AIMasterController:
    """Main AI orchestrator with MongoDB support"""

    def __init__(self, mongo_uri: str = None):
        self.mongo_uri = mongo_uri

        # Initialize components
        self.neuro_ai = None
        self.global_ai = None
        self.confidence = None
        self.reward_memory = None
        self.pnl_tracker = None

        # Initialize all components
        self._initialize_components()

        # Trade logger
        self.trade_logger = TradeLogger(mongo_uri)

        self.last_updated = None
        LOG.info("🤖 AI Master Controller v2.0 Initialized")

    def _initialize_components(self):
        """Initialize all AI components"""
        # 1. Neuro AI Engine
        if NeuroAIEngine:
            self.neuro_ai = NeuroAIEngine(self.mongo_uri)
        else:
            LOG.warning("NeuroAIEngine not available")

        # 2. Global AI Manager
        if GlobalAIManager:
            self.global_ai = GlobalAIManager(self.mongo_uri)
        else:
            LOG.warning("GlobalAIManager not available")

        # 3. Confidence Tracker
        self.confidence = ConfidenceTracker(self.mongo_uri)

        # 4. Reward Memory
        self.reward_memory = RewardMemory(self.mongo_uri)

        # 5. PnL Tracker
        self.pnl_tracker = PNLTracker(self.mongo_uri)

    def allow_entry(
        self,
        iv_now: float,
        iv_prev: Optional[float],
        noise: float,
        client_id: Optional[str] = None
    ) -> bool:
        """
        Main entry decision function
        Returns: True if entry allowed, False if blocked
        """
        try:
            # Get decision from Neuro AI
            if self.neuro_ai:
                decision = self.neuro_ai.allow_entry(iv_now, iv_prev, noise, self.global_ai)
            else:
                # Fallback decision logic
                decision = self._fallback_decision(iv_now, iv_prev, noise)

            # Get confidence for logging
            conf = self.confidence.get() if self.confidence else 0.5

            # Log decision
            log_data = {
                "type": "decision",
                "client_id": client_id,
                "iv_now": iv_now,
                "iv_prev": iv_prev,
                "noise": noise,
                "decision": "ALLOW" if decision else "BLOCK",
                "confidence": conf,
                "timestamp": datetime.now().isoformat()
            }

            if self.neuro_ai:
                log_data["ai_action"] = self.neuro_ai.last_action
                log_data["regime"] = self.neuro_ai.regime_strength()

            self.trade_logger.log_trade(log_data)

            LOG.info(
                f"🤖 AI Decision | IV: {iv_prev or 'N/A'}→{iv_now:.1f} | "
                f"Noise: {noise*10000:.1f}bps | "
                f"Client: {client_id or 'global'} | "
                f"Conf: {conf:.2f} | "
                f"{'✅ ALLOW' if decision else '❌ BLOCK'}"
            )

            return decision

        except Exception as e:
            LOG.error(f"[AI Decision ERROR] {e}")
            return False

    def _fallback_decision(self, iv_now: float, iv_prev: Optional[float], noise: float) -> bool:
        """Fallback decision logic if Neuro AI not available"""
        # Simple IV spike check
        if iv_prev and iv_now > iv_prev * 1.15:
            return False

        # Simple noise threshold
        base_threshold = 0.0018

        # Adjust based on confidence
        conf = self.confidence.get() if self.confidence else 0.5
        adjusted_threshold = base_threshold * (0.5 + conf * 0.5)

        return noise < adjusted_threshold

    def update_after_trade(
        self,
        pnl: float,
        iv: Optional[float] = None,
        noise: Optional[float] = None,
        client_id: Optional[str] = None
    ) -> None:
        """
        Update AI after trade completion
        """
        try:
            # 1. Update Neuro AI
            if self.neuro_ai:
                self.neuro_ai.update_after_trade(pnl, iv, noise, self.global_ai, client_id)

            # 2. Update Global AI Manager
            if self.global_ai and client_id:
                trade_details = {
                    "iv": iv,
                    "noise": noise,
                    "pnl": pnl,
                    "timestamp": datetime.now().isoformat()
                }
                self.global_ai.update_from_trade(client_id, pnl, trade_details)

            # 3. Update Confidence Tracker
            volatility = abs(iv or 15) / 15  # Simple volatility estimate
            self.confidence.update(pnl, volatility)

            # 4. Update Reward Memory
            action = self.neuro_ai.last_action if self.neuro_ai else "UNKNOWN"
            self.reward_memory.add(pnl, action, client_id)

            # 5. Update PnL Tracker
            pnl_results = self.pnl_tracker.update_pnl(pnl, client_id)

            # 6. Log the trade
            trade_log = {
                "type": "trade",
                "client_id": client_id,
                "pnl": pnl,
                "iv": iv,
                "noise": noise,
                "ai_action": self.neuro_ai.last_action if self.neuro_ai else "UNKNOWN",
                "confidence": self.confidence.get(),
                "regime": self.neuro_ai.regime_strength() if self.neuro_ai else "UNKNOWN",
                "pnl_updates": pnl_results,
                "timestamp": datetime.now().isoformat()
            }
            self.trade_logger.log_trade(trade_log)

            # 7. Update timestamp
            self.last_updated = datetime.now()

            LOG.info(
                f"🤖 AI Updated | PnL: ₹{pnl:+,.0f} | "
                f"Client: {client_id or 'global'} | "
                f"Confidence: {self.confidence.get():.2f}"
            )

        except Exception as e:
            LOG.error(f"[AI Update ERROR] {e}")

    def summary(self) -> Dict[str, Any]:
        """Get comprehensive AI summary"""
        summary = {
            "system": {
                "version": "AI Master Controller v2.0",
                "timestamp": datetime.now().isoformat(),
                "last_updated": self.last_updated.isoformat() if self.last_updated else None,
                "mongo_uri": self.mongo_uri
            }
        }

        # Add Neuro AI summary
        if self.neuro_ai:
            summary["neuro_ai"] = self.neuro_ai.summary()
            summary["neuro_performance"] = self.neuro_ai.get_performance_metrics()

        # Add Global AI summary
        if self.global_ai:
            summary["global_ai"] = self.global_ai.get_ai_summary()

        # Add confidence
        summary["confidence"] = self.confidence.get() if self.confidence else 0.5

        # Add reward memory stats
        summary["recent_performance"] = {
            "win_rate": self.reward_memory.win_rate(20),
            "avg_pnl": self.reward_memory.avg_pnl(20),
            "streak": self.reward_memory.streak(),
            "total_trades": len(self.reward_memory.rewards)
        }

        return summary

    def get_monthly_pnl(self, month: str = None) -> Dict[str, float]:
        """Get monthly PnL data"""
        if month is None:
            month = datetime.now().strftime("%Y-%m")

        try:
            if os.path.exists(self.pnl_tracker.monthly_file):
                with open(self.pnl_tracker.monthly_file, 'r') as f:
                    data = json.load(f)
                return data
        except:
            pass

        return {}

    def reset_all(self, hard_reset: bool = False) -> None:
        """Reset AI components (for testing)"""
        LOG.warning("Resetting AI components...")

        if hard_reset:
            # Reinitialize everything
            self._initialize_components()
            LOG.info("🔄 AI completely reset")
        else:
            # Soft reset - just clear some state
            self.last_updated = None
            if self.confidence:
                self.confidence.value = 0.5
                self.confidence.save()
            LOG.info("🔄 AI soft reset")

# =====================================================
# 5. TRADE LOGGER (MongoDB Enhanced)
# =====================================================
class TradeLogger:
    """Enhanced trade logger with MongoDB"""

    def __init__(self, mongo_uri: str = None):
        self.log_file = "data/trade_log.json"
        self.mongo_uri = mongo_uri
        self.mongo_connected = False

        self.ensure_log_file()
        self._init_mongo()

    def _init_mongo(self):
        """Initialize MongoDB connection"""
        if not self.mongo_uri:
            return

        try:
            from pymongo import MongoClient
            client = MongoClient(self.mongo_uri, serverSelectionTimeoutMS=3000)
            client.admin.command('ping')
            self.db = client["trade_logs_db"]
            self.mongo_connected = True
            LOG.info("✅ Trade Logger MongoDB Connected")
        except:
            self.mongo_connected = False

    def ensure_log_file(self):
        """Create log file if doesn't exist"""
        if not os.path.exists(self.log_file):
            with open(self.log_file, 'w') as f:
                json.dump([], f)

    def log_trade(self, trade_data: Dict[str, Any]):
        """Log a trade to MongoDB and local file"""
        try:
            # Ensure timestamp
            if 'timestamp' not in trade_data:
                trade_data['timestamp'] = datetime.now().isoformat()

            # Log to MongoDB if available
            if self.mongo_connected:
                try:
                    # Convert timestamp string to datetime object for MongoDB
                    mongo_data = trade_data.copy()
                    mongo_data['timestamp'] = datetime.fromisoformat(mongo_data['timestamp'].replace('Z', '+00:00'))
                    self.db.trades.insert_one(mongo_data)
                except Exception as e:
                    LOG.error(f"MongoDB log error: {e}")
                    self.mongo_connected = False

            # Always log to local file
            with open(self.log_file, 'r') as f:
                logs = json.load(f)

            logs.append(trade_data)

            # Keep only last 1000 trades
            if len(logs) > 1000:
                logs = logs[-1000:]

            with open(self.log_file, 'w') as f:
                json.dump(logs, f, indent=2)

        except Exception as e:
            LOG.error(f"[Trade Log ERROR] {e}")

# =====================================================
# 6. CONVENIENCE FUNCTIONS
# =====================================================
def should_allow_entry(
    iv_now: float, 
    iv_prev: Optional[float], 
    noise: float, 
    client_id: Optional[str] = None,
    mongo_uri: str = None
) -> bool:
    """Quick decision function"""
    return AIMasterController(mongo_uri).allow_entry(iv_now, iv_prev, noise, client_id)

def update_ai_from_trade(
    pnl: float, 
    iv: Optional[float] = None, 
    noise: Optional[float] = None, 
    client_id: Optional[str] = None,
    mongo_uri: str = None
) -> None:
    """Quick update function"""
    AIMasterController(mongo_uri).update_after_trade(pnl, iv, noise, client_id)

def get_ai_summary(mongo_uri: str = None) -> Dict[str, Any]:
    """Quick summary function"""
    return AIMasterController(mongo_uri).summary()

# =====================================================
# 7. DEMO & TESTING
# =====================================================
def demo_ai_master():
    """Demonstrate AI Master functionality"""
    print("=" * 60)
    print("🤖 AI MASTER CONTROLLER v2.0 - DEMO")
    print("=" * 60)

    # Initialize with MongoDB (if available)
    mongo_uri = "mongodb://localhost:27017/"
    master = AIMasterController(mongo_uri)

    # Demo 1: Get initial summary
    print("\n📊 Initial AI Summary:")
    summary = master.summary()

    print(f"System Version: {summary['system']['version']}")
    print(f"MongoDB URI: {summary['system']['mongo_uri']}")

    if 'neuro_ai' in summary:
        print(f"\nNeuro AI:")
        print(f"  Regime: {summary['neuro_ai']['regime']}")
        print(f"  Trades: {summary['neuro_ai']['total_trades']}")
        print(f"  RL States: {summary['neuro_ai']['rl_states_learned']}")

    if 'global_ai' in summary:
        print(f"\nGlobal AI:")
        print(f"  Confidence: {summary['global_ai']['confidence']}")
        print(f"  Win Rate: {summary['global_ai']['win_rate']}")
        print(f"  Total Profit: ₹{summary['global_ai']['total_profit']:,.0f}")

    # Demo 2: Make a decision
    print("\n🎯 Making Entry Decision:")
    decision = master.allow_entry(
        iv_now=16.5,
        iv_prev=15.2,
        noise=0.0018,
        client_id="demo_client_001"
    )
    print(f"Decision: {'✅ ENTRY ALLOWED' if decision else '❌ ENTRY BLOCKED'}")

    # Demo 3: Update after trade
    if decision:
        print("\n📈 Simulating Trade Update:")
        master.update_after_trade(
            pnl=12500.50,
            iv=16.8,
            noise=0.0021,
            client_id="demo_client_001"
        )

    # Demo 4: Show updated summary
    print("\n📊 Updated AI Summary:")
    updated = master.summary()

    print(f"Confidence: {updated['confidence']:.3f}")
    print(f"Recent Win Rate: {updated['recent_performance']['win_rate']:.1%}")
    print(f"Current Streak: {updated['recent_performance']['streak']['type']} "
          f"({updated['recent_performance']['streak']['count']})")

    print("\n" + "=" * 60)
    print("✅ AI Master Controller is ready!")
    print("=" * 60)

# =====================================================
# 8. MAIN EXECUTION
# =====================================================
if __name__ == "__main__":
    # Run demo
    demo_ai_master()

    # Usage instructions
    print("\n🚀 USAGE:")
    print("""
    # Basic usage
    from ai_master_controller import AIMasterController

    # Initialize with MongoDB
    master = AIMasterController("mongodb://localhost:27017/")

    # Make decision
    decision = master.allow_entry(15.5, 14.2, 0.0015, 'client_001')

    # Update after trade
    if decision:
        master.update_after_trade(10000, 15.8, 0.0012, 'client_001')

    # Get summary
    summary = master.summary()

    # Quick functions
    from ai_master_controller import should_allow_entry, update_ai_from_trade
    decision = should_allow_entry(15.5, 14.2, 0.0015, 'client_001')
    update_ai_from_trade(10000, 15.8, 0.0012, 'client_001')
    """)