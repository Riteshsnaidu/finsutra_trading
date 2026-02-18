# =====================================================
# NEURO AI ENGINE v2.0 - MongoDB Edition
# Full RL + EMA Noise + Auto Threshold + State Compression
# January 2026
# =====================================================

import numpy as np
from datetime import datetime
import json
import os
import ast
import random
import logging
from typing import Dict, Tuple, List, Optional, Union, Any
from threading import Lock

try:
    from pymongo import MongoClient
    MONGODB_AVAILABLE = True
except ImportError:
    MONGODB_AVAILABLE = False

LOG = logging.getLogger(__name__)

# =====================================================
# MONGO DB MANAGER (Internal)
# =====================================================
class NeuroMongoManager:
    def __init__(self, connection_string=None):
        self.connection_string = connection_string or os.getenv("MONGODB_URI", "mongodb://localhost:27017/")
        self.client = None
        self.db = None
        self.connected = False
        self.lock = Lock()

        if MONGODB_AVAILABLE:
            self.connect()

    def connect(self):
        if not MONGODB_AVAILABLE:
            return False
        try:
            self.client = MongoClient(self.connection_string, serverSelectionTimeoutMS=3000)
            self.client.admin.command('ping')
            self.db = self.client["neuro_ai_db"]
            self.connected = True
            LOG.info("✅ Neuro AI MongoDB Connected")
            return True
        except Exception as e:
            LOG.warning(f"❌ Neuro MongoDB: {e}")
            self.connected = False
            return False

    def save_rl_state(self, state_key: Tuple, action: str, value: float):
        if not self.connected:
            return False
        try:
            self.db.rl_q_values.update_one(
                {"state": str(state_key), "action": action},
                {"$set": {"value": value, "updated": datetime.now()}},
                upsert=True
            )
            return True
        except:
            return False

    def load_rl_states(self) -> Dict:
        if not self.connected:
            return {}
        try:
            states = {}
            cursor = self.db.rl_q_values.find({})
            for doc in cursor:
                try:
                    state_tuple = ast.literal_eval(doc["state"])
                    states[(state_tuple, doc["action"])] = doc["value"]
                except:
                    continue
            return states
        except:
            return {}

    def save_ai_memory(self, memory_data: Dict):
        if not self.connected:
            return False
        try:
            self.db.ai_memory.update_one(
                {"type": "master"},
                {"$set": {"data": memory_data, "updated": datetime.now()}},
                upsert=True
            )
            return True
        except:
            return False

    def load_ai_memory(self) -> Dict:
        if not self.connected:
            return {}
        try:
            doc = self.db.ai_memory.find_one({"type": "master"})
            return doc.get("data", {}) if doc else {}
        except:
            return {}

# =====================================================
# RL POLICY (MongoDB-backed)
# =====================================================
class NeuroRLPolicy:
    def __init__(self, mongo_manager: NeuroMongoManager, alpha: float = 0.12):
        self.mongo = mongo_manager
        self.alpha = alpha
        self.epsilon = 0.08
        self.epsilon_min = 0.01
        self.epsilon_decay = 0.995
        self.q: Dict[Tuple, float] = {}
        self.load_from_mongo()

    def load_from_mongo(self):
        """Load Q-values from MongoDB"""
        if self.mongo.connected:
            self.q = self.mongo.load_rl_states()
            LOG.info(f"Neuro RL: Loaded {len(self.q)} states from MongoDB")
        else:
            # Fallback to local file
            try:
                if os.path.exists("data/neuro_rl_q.json"):
                    with open("data/neuro_rl_q.json", "r") as f:
                        data = json.load(f)
                        self.q = {ast.literal_eval(k): v for k, v in data.items()}
            except:
                self.q = {}

    def save_to_mongo(self):
        """Save Q-values to MongoDB"""
        for (state, action), value in self.q.items():
            self.mongo.save_rl_state(state, action, value)

        # Also save locally as backup
        try:
            os.makedirs("data", exist_ok=True)
            with open("data/neuro_rl_q.json", "w") as f:
                json.dump({str(k): v for k, v in self.q.items()}, f)
        except:
            pass

    def update(self, state: Tuple, action: str, reward: float) -> None:
        key = (state, action)
        old_value = self.q.get(key, 0.0)
        self.q[key] = old_value + self.alpha * (reward - old_value)
        self.save_to_mongo()  # Save after each update

    def choose(self, state: Tuple) -> str:
        if random.random() < self.epsilon:
            return random.choice(["ALLOW", "BLOCK"])

        allow_value = self.q.get((state, "ALLOW"), 0.0)
        block_value = self.q.get((state, "BLOCK"), 0.0)
        return "ALLOW" if allow_value >= block_value else "BLOCK"

    def decay_epsilon(self) -> None:
        self.epsilon = max(self.epsilon_min, self.epsilon * self.epsilon_decay)

# =====================================================
# MAIN NEURO AI ENGINE
# =====================================================
class NeuroAIEngine:
    STATE_FILE = "data/neuro_ai_state.json"
    IV_SPIKE_THRESHOLD = 1.20
    PNL_CLIP_MIN = -50000
    PNL_CLIP_MAX = 100000
    NOISE_EMA_ALPHA = 0.3

    def __init__(self, mongo_uri: str = None):
        # MongoDB connection
        self.mongo = NeuroMongoManager(mongo_uri)

        # RL component
        self.rl = NeuroRLPolicy(self.mongo)

        # Memory banks
        self.memory_pnl: List[float] = []
        self.memory_iv: List[float] = []
        self.memory_noise_ema: List[float] = []

        # State tracking
        self.last_state: Optional[Tuple] = None
        self.last_action: Optional[str] = None

        # Load previous state
        self.load_state()

        LOG.info(f"🧠 Neuro AI Engine v2.0 Initialized | MongoDB: {self.mongo.connected}")

    # -------------------------------------------------
    # STATE MANAGEMENT (MongoDB + Local)
    # -------------------------------------------------
    def load_state(self):
        """Load AI state from MongoDB or local file"""
        # Try MongoDB first
        if self.mongo.connected:
            memory_data = self.mongo.load_ai_memory()
            if memory_data:
                self.memory_pnl = memory_data.get("memory_pnl", [])
                self.memory_iv = memory_data.get("memory_iv", [])
                self.memory_noise_ema = memory_data.get("memory_noise_ema", [])
                LOG.info(f"Neuro AI: Loaded state from MongoDB")
                return

        # Fallback to local file
        if os.path.exists(self.STATE_FILE):
            try:
                with open(self.STATE_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.memory_pnl = data.get("memory_pnl", [])
                self.memory_iv = data.get("memory_iv", [])
                self.memory_noise_ema = data.get("memory_noise_ema", [])
                LOG.info(f"Neuro AI: Loaded state from local file")
            except Exception as e:
                LOG.error(f"Neuro AI load error: {e}")

    def save_state(self):
        """Save current state to MongoDB and local file"""
        data = {
            "memory_pnl": self.memory_pnl[-40:],
            "memory_iv": self.memory_iv[-20:],
            "memory_noise_ema": self.memory_noise_ema[-20:],
            "last_updated": datetime.now().isoformat()
        }

        # Save to MongoDB
        self.mongo.save_ai_memory(data)

        # Also save locally as backup
        os.makedirs("data", exist_ok=True)
        with open(self.STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)

    # -------------------------------------------------
    # CORE ENGINE METHODS
    # -------------------------------------------------
    def detect_iv_spike(self, iv_now: float, iv_prev: Optional[float]) -> bool:
        if iv_prev is None or iv_prev <= 0:
            return False
        return iv_now > iv_prev * self.IV_SPIKE_THRESHOLD

    def update_noise_ema(self, noise: float) -> float:
        if not self.memory_noise_ema:
            ema = noise
        else:
            ema = self.NOISE_EMA_ALPHA * noise + (1 - self.NOISE_EMA_ALPHA) * self.memory_noise_ema[-1]

        self.memory_noise_ema.append(ema)
        if len(self.memory_noise_ema) > 20:
            self.memory_noise_ema.pop(0)

        return ema

    def update_memory(self, pnl: float, iv: Optional[float] = None, noise: Optional[float] = None) -> float:
        pnl_clipped = float(np.clip(pnl, self.PNL_CLIP_MIN, self.PNL_CLIP_MAX))

        self.memory_pnl.append(pnl_clipped)
        if len(self.memory_pnl) > 40:
            self.memory_pnl.pop(0)

        if iv is not None:
            self.memory_iv.append(iv)
            if len(self.memory_iv) > 20:
                self.memory_iv.pop(0)

        if noise is not None:
            self.update_noise_ema(noise)

        return pnl_clipped

    def regime_strength(self) -> str:
        if len(self.memory_pnl) < 10:
            return "MEDIUM"

        recent = self.memory_pnl[-10:]
        win_rate = sum(1 for p in recent if p > 0) / len(recent)
        avg_abs_pnl = np.mean([abs(p) for p in recent])

        if win_rate > 0.70 and avg_abs_pnl > 15000:
            return "STRONG"
        elif win_rate > 0.55 and avg_abs_pnl > 8000:
            return "MEDIUM"
        else:
            return "WEAK"

    def auto_base_threshold(self) -> float:
        if len(self.memory_pnl) < 15:
            return 0.0018

        recent = self.memory_pnl[-20:]
        wins = [p for p in recent if p > 0]
        losses = [p for p in recent if p <= 0]

        if len(wins) > len(losses):
            return 0.0022
        else:
            return 0.0016

    def get_state(self, iv_now: float, noise_ema: float) -> Tuple[str, str, str]:
        regime = self.regime_strength()

        if iv_now > 25:
            iv_state = "VERY_HIGH"
        elif iv_now > 18:
            iv_state = "HIGH"
        else:
            iv_state = "LOW"

        if noise_ema < 0.0012:
            noise_state = "CLEAN"
        elif noise_ema < 0.0025:
            noise_state = "OK"
        else:
            noise_state = "BAD"

        return (regime, iv_state, noise_state)

    # -------------------------------------------------
    # MAIN DECISION ENGINE
    # -------------------------------------------------
    def allow_entry(
        self,
        iv_now: float,
        iv_prev: Optional[float],
        noise: float,
        global_ai: Optional[Any] = None
    ) -> bool:
        try:
            # 1. HARD SAFETY CHECK
            if self.detect_iv_spike(iv_now, iv_prev):
                self.last_action = "BLOCK"
                return False

            # 2. Noise smoothing
            noise_ema = self.update_noise_ema(noise)

            # 3. Get current state
            state = self.get_state(iv_now, noise_ema)

            # 4. RL decision
            rl_action = self.rl.choose(state)

            # 5. Auto base threshold
            base_threshold = self.auto_base_threshold()

            # 6. Performance metrics
            if len(self.memory_pnl) >= 5:
                recent = self.memory_pnl[-20:]
                recent_winrate = sum(1 for p in recent if p > 0) / len(recent)
                avg_pnl_last20 = np.mean([abs(p) for p in recent])
            else:
                recent_winrate = 0.5
                avg_pnl_last20 = 0.0

            # 7. Regime confidence
            regime_conf = {"STRONG": 0.9, "MEDIUM": 0.65, "WEAK": 0.35}[self.regime_strength()]

            # 8. Dynamic threshold multiplier
            multiplier = 0.55
            multiplier += 0.35 * regime_conf
            multiplier += 0.30 * recent_winrate

            if avg_pnl_last20 > 18000:
                multiplier += 0.25

            # 9. Global AI influence
            if global_ai:
                global_conf = global_ai.data.get("confidence", 0.5)
                if global_conf < 0.25:
                    multiplier *= 0.4
                elif global_conf < 0.35:
                    multiplier *= 0.6
                elif global_conf > 0.75:
                    multiplier *= 1.15

            # 10. Calculate dynamic threshold
            dynamic_threshold = base_threshold * multiplier

            # 11. Final decision
            decision = (noise_ema < dynamic_threshold) and (rl_action == "ALLOW")

            # 12. Update state tracking
            self.last_state = state
            self.last_action = "ALLOW" if decision else "BLOCK"

            return decision

        except Exception as e:
            LOG.error(f"[Neuro AI ERROR] Decision failed: {e}")
            self.last_action = "BLOCK"
            return False

    # -------------------------------------------------
    # POST-TRADE UPDATE
    # -------------------------------------------------
    def update_after_trade(
        self,
        pnl: float,
        iv: Optional[float] = None,
        noise: Optional[float] = None,
        global_ai: Optional[Any] = None,
        client_id: Optional[str] = None
    ) -> None:
        # 1. Update memory with clipped PnL
        pnl_clipped = self.update_memory(pnl, iv, noise)

        # 2. RL update
        if self.last_state and self.last_action:
            reward = np.tanh(pnl_clipped / 15000) * 5
            self.rl.update(self.last_state, self.last_action, reward)
            self.rl.decay_epsilon()

        # 3. Save state
        self.save_state()

        LOG.info(f"Neuro AI: Updated after trade | PnL: ₹{pnl_clipped:+,.0f}")

    # -------------------------------------------------
    # ANALYTICS & MONITORING
    # -------------------------------------------------
    def summary(self) -> Dict[str, Any]:
        return {
            "regime": self.regime_strength(),
            "total_trades": len(self.memory_pnl),
            "rl_states_learned": len(self.rl.q),
            "current_epsilon": round(self.rl.epsilon, 4),
            "last_action": self.last_action,
            "mongo_connected": self.mongo.connected,
            "avg_noise_ema": round(np.mean(self.memory_noise_ema[-5:]), 6) if self.memory_noise_ema else 0,
            "recent_winrate": self._calculate_recent_winrate(10),
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }

    def _calculate_recent_winrate(self, n: int = 10) -> float:
        if len(self.memory_pnl) < n:
            return 0.5
        recent = self.memory_pnl[-n:]
        return sum(1 for p in recent if p > 0) / len(recent)

    def get_performance_metrics(self) -> Dict[str, float]:
        if not self.memory_pnl:
            return {"total_trades": 0, "winrate": 0.5, "avg_pnl": 0}

        wins = [p for p in self.memory_pnl if p > 0]
        losses = [p for p in self.memory_pnl if p <= 0]

        return {
            "total_trades": len(self.memory_pnl),
            "winrate": len(wins) / len(self.memory_pnl) if self.memory_pnl else 0,
            "avg_win": np.mean(wins) if wins else 0,
            "avg_loss": np.mean(losses) if losses else 0,
            "profit_factor": abs(np.sum(wins) / np.sum(losses)) if losses and np.sum(losses) != 0 else 0
        }

# =====================================================
# USAGE EXAMPLE
# =====================================================
if __name__ == "__main__":
    # Initialize with MongoDB
    ai = NeuroAIEngine("mongodb://localhost:27017/")

    print("=" * 50)
    print("NEURO AI ENGINE v2.0 - MongoDB Edition")
    print("=" * 50)

    summary = ai.summary()
    for key, value in summary.items():
        print(f"{key:25}: {value}")

    print("\n📈 Performance Metrics:")
    metrics = ai.get_performance_metrics()
    for key, value in metrics.items():
        if isinstance(value, float):
            print(f"{key:20}: {value:.2f}")
        else:
            print(f"{key:20}: {value}")