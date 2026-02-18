# =====================================================
# REWARD MEMORY DB v2.0 - MongoDB Enhanced
# Advanced trade reward memory with persistence
# January 2026
# =====================================================

import json
import os
import logging
from datetime import datetime, timedelta
from threading import Lock
from typing import Dict, List, Optional, Tuple, Any
import numpy as np
from collections import deque

try:
    from pymongo import MongoClient, ASCENDING, DESCENDING
    from pymongo.errors import ConnectionFailure
    MONGODB_AVAILABLE = True
except ImportError:
    MONGODB_AVAILABLE = False

LOG = logging.getLogger(__name__)

class RewardMemoryDB:
    """Advanced reward memory with MongoDB support"""

    def __init__(self, mongo_uri: str = None, client_id: str = "global", max_items: int = 100):
        self.mongo_uri = mongo_uri or os.getenv("MONGODB_URI", "mongodb://localhost:27017/")
        self.client_id = client_id
        self.max_items = max_items

        # In-memory cache for performance
        self.rewards_cache = deque(maxlen=max_items)
        self.metrics_cache = {}

        # MongoDB connection
        self.client = None
        self.db = None
        self.connected = False

        # Lock for thread safety
        self.lock = Lock()

        # Initialize
        self._init_mongo()
        self.load()

        LOG.info(f"✅ Reward Memory DB initialized for {client_id} | MongoDB: {self.connected}")

    def _init_mongo(self):
        """Initialize MongoDB connection"""
        if not MONGODB_AVAILABLE:
            LOG.warning("MongoDB driver not available")
            return

        try:
            self.client = MongoClient(self.mongo_uri, serverSelectionTimeoutMS=5000)
            self.client.admin.command('ping')
            self.db = self.client["reward_memory_db"]
            self.connected = True

            # Create indexes
            self._create_indexes()

        except Exception as e:
            LOG.warning(f"MongoDB connection failed: {e}")
            self.connected = False

    def _create_indexes(self):
        """Create MongoDB indexes"""
        try:
            self.db.rewards.create_index([
                ("client_id", ASCENDING),
                ("timestamp", DESCENDING)
            ])

            self.db.reward_metrics.create_index([
                ("client_id", ASCENDING),
                ("period", ASCENDING)
            ], unique=True)

        except Exception as e:
            LOG.error(f"Index creation error: {e}")

    def load(self):
        """Load rewards from MongoDB or local file"""
        # Try MongoDB first
        if self.connected:
            try:
                # Load recent rewards
                cursor = self.db.rewards.find(
                    {"client_id": self.client_id}
                ).sort("timestamp", DESCENDING).limit(self.max_items)

                rewards_list = []
                for doc in cursor:
                    reward = {
                        "pnl": doc.get("pnl", 0),
                        "timestamp": doc.get("timestamp"),
                        "action": doc.get("action", "UNKNOWN"),
                        "client_id": doc.get("client_id", self.client_id),
                        "metadata": doc.get("metadata", {}),
                        "trade_id": doc.get("trade_id")
                    }
                    rewards_list.append(reward)

                # Add to cache (oldest first)
                self.rewards_cache.clear()
                for reward in reversed(rewards_list):
                    self.rewards_cache.append(reward)

                # Load metrics
                self._load_metrics()

                LOG.info(f"Loaded {len(self.rewards_cache)} rewards from MongoDB for {self.client_id}")
                return

            except Exception as e:
                LOG.error(f"MongoDB load error: {e}")
                self.connected = False

        # Fallback to local file
        self._load_from_file()

    def _load_from_file(self):
        """Load rewards from local JSON file"""
        file_path = f"data/rewards_{self.client_id}.json"
        try:
            os.makedirs("data", exist_ok=True)
            if os.path.exists(file_path):
                with open(file_path, "r") as f:
                    data = json.load(f)

                # Load rewards
                rewards_data = data.get("rewards", [])
                self.rewards_cache.clear()
                for reward in rewards_data[-self.max_items:]:
                    self.rewards_cache.append(reward)

                # Load metrics
                self.metrics_cache = data.get("metrics", {})

                LOG.info(f"Loaded {len(self.rewards_cache)} rewards from file for {self.client_id}")
            else:
                # Initialize empty file
                self._save_to_file()

        except Exception as e:
            LOG.error(f"File load error: {e}")
            self.rewards_cache.clear()

    def _load_metrics(self):
        """Load metrics from MongoDB"""
        if not self.connected:
            return

        try:
            # Load daily metrics for last 30 days
            thirty_days_ago = datetime.now() - timedelta(days=30)

            cursor = self.db.reward_metrics.find({
                "client_id": self.client_id,
                "period": {"$gte": thirty_days_ago.strftime("%Y-%m-%d")}
            })

            self.metrics_cache = {}
            for doc in cursor:
                period = doc.get("period")
                self.metrics_cache[period] = {
                    "total_pnl": doc.get("total_pnl", 0),
                    "trade_count": doc.get("trade_count", 0),
                    "win_count": doc.get("win_count", 0),
                    "loss_count": doc.get("loss_count", 0),
                    "max_win": doc.get("max_win", 0),
                    "max_loss": doc.get("max_loss", 0)
                }

        except Exception as e:
            LOG.error(f"Metrics load error: {e}")

    def add(self, pnl: float, action: str = "UNKNOWN", metadata: Dict = None, trade_id: str = None):
        """
        Add a new reward to memory

        Args:
            pnl: Profit/Loss amount
            action: Trade action (ALLOW/BLOCK/UNKNOWN)
            metadata: Additional trade metadata
            trade_id: Unique trade identifier
        """
        with self.lock:
            # Create reward entry
            reward_entry = {
                "pnl": pnl,
                "timestamp": datetime.now(),
                "action": action,
                "client_id": self.client_id,
                "metadata": metadata or {},
                "trade_id": trade_id or f"trade_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}"
            }

            # Add to cache
            self.rewards_cache.append(reward_entry)

            # Save to MongoDB
            if self.connected:
                try:
                    # Save reward
                    self.db.rewards.insert_one(reward_entry.copy())

                    # Update daily metrics
                    self._update_daily_metrics(pnl, action)

                    # Trim old data (keep last 5000 entries per client)
                    count = self.db.rewards.count_documents({"client_id": self.client_id})
                    if count > 5000:
                        oldest = self.db.rewards.find(
                            {"client_id": self.client_id}
                        ).sort("timestamp", ASCENDING).limit(count - 5000)

                        ids_to_delete = [doc["_id"] for doc in oldest]
                        self.db.rewards.delete_many({"_id": {"$in": ids_to_delete}})

                except Exception as e:
                    LOG.error(f"MongoDB save error: {e}")
                    self.connected = False

            # Always save to local file
            self._save_to_file()

            LOG.debug(f"Reward added: PnL ₹{pnl:+,.0f} | Action: {action}")

    def _update_daily_metrics(self, pnl: float, action: str):
        """Update daily metrics in MongoDB"""
        if not self.connected:
            return

        try:
            today = datetime.now().strftime("%Y-%m-%d")

            update_data = {
                "$inc": {
                    "total_pnl": pnl,
                    "trade_count": 1,
                    "win_count": 1 if pnl > 0 else 0,
                    "loss_count": 1 if pnl <= 0 else 0
                },
                "$set": {
                    "client_id": self.client_id,
                    "last_updated": datetime.now()
                }
            }

            # Update max win/loss
            if pnl > 0:
                update_data["$max"] = {"max_win": pnl}
            else:
                update_data["$min"] = {"max_loss": pnl}

            self.db.reward_metrics.update_one(
                {"client_id": self.client_id, "period": today},
                update_data,
                upsert=True
            )

        except Exception as e:
            LOG.error(f"Metrics update error: {e}")

    def _save_to_file(self):
        """Save rewards to local JSON file"""
        file_path = f"data/rewards_{self.client_id}.json"
        try:
            data = {
                "client_id": self.client_id,
                "rewards": list(self.rewards_cache),
                "metrics": self.metrics_cache,
                "last_saved": datetime.now().isoformat(),
                "total_rewards": len(self.rewards_cache)
            }

            os.makedirs("data", exist_ok=True)
            with open(file_path, "w") as f:
                json.dump(data, f, indent=2, default=str)

        except Exception as e:
            LOG.error(f"File save error: {e}")

    def win_rate(self, lookback: Optional[int] = None) -> float:
        """
        Calculate win rate

        Args:
            lookback: Number of recent trades to consider (None = all)

        Returns:
            Win rate (0.0 to 1.0)
        """
        with self.lock:
            if not self.rewards_cache:
                return 0.5

            # Get rewards to analyze
            if lookback:
                rewards = list(self.rewards_cache)[-lookback:]
            else:
                rewards = list(self.rewards_cache)

            if not rewards:
                return 0.5

            wins = sum(1 for r in rewards if r["pnl"] > 0)
            return wins / len(rewards)

    def avg_pnl(self, lookback: Optional[int] = None) -> float:
        """
        Calculate average PnL

        Args:
            lookback: Number of recent trades to consider (None = all)

        Returns:
            Average PnL
        """
        with self.lock:
            if not self.rewards_cache:
                return 0.0

            if lookback:
                rewards = list(self.rewards_cache)[-lookback:]
            else:
                rewards = list(self.rewards_cache)

            if not rewards:
                return 0.0

            return sum(r["pnl"] for r in rewards) / len(rewards)

    def sharpe_ratio(self, lookback: int = 20, risk_free_rate: float = 0.0) -> float:
        """
        Calculate Sharpe ratio

        Args:
            lookback: Number of recent trades to consider
            risk_free_rate: Risk-free rate (default 0)

        Returns:
            Sharpe ratio
        """
        with self.lock:
            if len(self.rewards_cache) < lookback:
                return 0.0

            rewards = list(self.rewards_cache)[-lookback:]
            pnls = [r["pnl"] for r in rewards]

            if not pnls:
                return 0.0

            avg_return = np.mean(pnls)
            std_return = np.std(pnls)

            if std_return == 0:
                return 0.0

            return (avg_return - risk_free_rate) / std_return

    def max_drawdown(self, lookback: int = 50) -> float:
        """
        Calculate maximum drawdown

        Args:
            lookback: Number of recent trades to consider

        Returns:
            Maximum drawdown (positive number)
        """
        with self.lock:
            if len(self.rewards_cache) < 2:
                return 0.0

            rewards = list(self.rewards_cache)[-lookback:]
            pnls = [r["pnl"] for r in rewards]

            cumulative = np.cumsum(pnls)
            running_max = np.maximum.accumulate(cumulative)
            drawdown = (cumulative - running_max) / np.where(running_max != 0, running_max, 1)

            return abs(np.min(drawdown)) if np.min(drawdown) < 0 else 0.0

    def streak(self) -> Dict[str, Any]:
        """
        Get current win/loss streak

        Returns:
            Dictionary with streak type and count
        """
        with self.lock:
            if not self.rewards_cache:
                return {"type": "none", "count": 0, "total_pnl": 0}

            current_type = None
            count = 0
            total_pnl = 0

            # Check from most recent backwards
            for reward in reversed(self.rewards_cache):
                reward_type = "win" if reward["pnl"] > 0 else "loss"

                if current_type is None:
                    current_type = reward_type
                    count = 1
                    total_pnl = reward["pnl"]
                elif reward_type == current_type:
                    count += 1
                    total_pnl += reward["pnl"]
                else:
                    break

            return {
                "type": current_type,
                "count": count,
                "total_pnl": total_pnl,
                "avg_pnl": total_pnl / count if count > 0 else 0
            }

    def get_recent(self, limit: int = 20) -> List[Dict]:
        """
        Get recent rewards

        Args:
            limit: Number of recent rewards to return

        Returns:
            List of recent reward dictionaries
        """
        with self.lock:
            rewards = list(self.rewards_cache)
            return rewards[-limit:] if rewards else []

    def get_performance_report(self, lookback_days: int = 30) -> Dict[str, Any]:
        """
        Generate comprehensive performance report

        Args:
            lookback_days: Number of days to look back

        Returns:
            Performance report dictionary
        """
        with self.lock:
            # Filter rewards by date
            cutoff_date = datetime.now() - timedelta(days=lookback_days)
            recent_rewards = [
                r for r in self.rewards_cache 
                if isinstance(r["timestamp"], datetime) and r["timestamp"] >= cutoff_date
            ]

            if not recent_rewards:
                return {
                    "period": f"last_{lookback_days}_days",
                    "trade_count": 0,
                    "total_pnl": 0,
                    "avg_pnl": 0,
                    "win_rate": 0,
                    "message": "No trades in period"
                }

            # Calculate metrics
            pnls = [r["pnl"] for r in recent_rewards]
            wins = [p for p in pnls if p > 0]
            losses = [p for p in pnls if p <= 0]

            total_pnl = sum(pnls)
            avg_pnl = total_pnl / len(pnls)
            win_rate = len(wins) / len(pnls)

            # Advanced metrics
            profit_factor = abs(sum(wins) / sum(losses)) if losses and sum(losses) != 0 else 0
            expectancy = (win_rate * np.mean(wins) if wins else 0) + \
                        ((1 - win_rate) * np.mean(losses) if losses else 0)

            return {
                "period": f"last_{lookback_days}_days",
                "trade_count": len(recent_rewards),
                "total_pnl": round(total_pnl, 2),
                "avg_pnl": round(avg_pnl, 2),
                "win_rate": round(win_rate, 3),
                "profit_factor": round(profit_factor, 2),
                "expectancy": round(expectancy, 2),
                "max_win": round(max(wins), 2) if wins else 0,
                "max_loss": round(min(losses), 2) if losses else 0,
                "sharpe_ratio": round(self.sharpe_ratio(min(20, len(recent_rewards))), 2),
                "max_drawdown": round(self.max_drawdown(min(50, len(recent_rewards))), 3),
                "current_streak": self.streak(),
                "start_date": min(r["timestamp"] for r in recent_rewards).strftime("%Y-%m-%d"),
                "end_date": max(r["timestamp"] for r in recent_rewards).strftime("%Y-%m-%d")
            }

    def summary(self) -> Dict[str, Any]:
        """Get summary of reward memory"""
        with self.lock:
            return {
                "client_id": self.client_id,
                "total_rewards": len(self.rewards_cache),
                "win_rate": self.win_rate(),
                "avg_pnl": self.avg_pnl(),
                "current_streak": self.streak(),
                "mongo_connected": self.connected,
                "cache_size": len(self.rewards_cache),
                "max_items": self.max_items,
                "last_updated": datetime.now().isoformat()
            }

    def clear(self, confirm: bool = False):
        """
        Clear all rewards (use with caution)

        Args:
            confirm: Must be True to actually clear
        """
        if not confirm:
            LOG.warning("Clear operation requires confirm=True")
            return

        with self.lock:
            # Clear cache
            self.rewards_cache.clear()
            self.metrics_cache.clear()

            # Clear MongoDB
            if self.connected:
                try:
                    self.db.rewards.delete_many({"client_id": self.client_id})
                    self.db.reward_metrics.delete_many({"client_id": self.client_id})
                except Exception as e:
                    LOG.error(f"MongoDB clear error: {e}")

            # Clear local file
            file_path = f"data/rewards_{self.client_id}.json"
            try:
                if os.path.exists(file_path):
                    os.remove(file_path)
            except Exception as e:
                LOG.error(f"File clear error: {e}")

            LOG.warning(f"Cleared all rewards for {self.client_id}")

# =====================================================
# REWARD MEMORY MANAGER (Multi-client)
# =====================================================
class RewardMemoryManager:
    """Manager for multiple reward memory instances"""

    def __init__(self, mongo_uri: str = None):
        self.mongo_uri = mongo_uri
        self.memories: Dict[str, RewardMemoryDB] = {}
        self.lock = Lock()

        LOG.info(f"✅ Reward Memory Manager initialized")

    def get_memory(self, client_id: str = "global") -> RewardMemoryDB:
        """Get or create reward memory for client"""
        with self.lock:
            if client_id not in self.memories:
                self.memories[client_id] = RewardMemoryDB(self.mongo_uri, client_id)

            return self.memories[client_id]

    def add_reward(self, client_id: str, pnl: float, action: str = "UNKNOWN", metadata: Dict = None):
        """Add reward for specific client"""
        memory = self.get_memory(client_id)
        memory.add(pnl, action, metadata)

    def get_global_performance(self, lookback_days: int = 30) -> Dict[str, Any]:
        """Get global performance across all clients"""
        with self.lock:
            if not self.memories:
                return {"total_clients": 0, "message": "No client data"}

            all_reports = []
            total_pnl = 0
            total_trades = 0

            for client_id, memory in self.memories.items():
                report = memory.get_performance_report(lookback_days)
                all_reports.append({
                    "client_id": client_id,
                    **report
                })

                total_pnl += report.get("total_pnl", 0)
                total_trades += report.get("trade_count", 0)

            # Calculate weighted averages
            weighted_win_rate = 0
            weighted_avg_pnl = 0

            for report in all_reports:
                trades = report.get("trade_count", 0)
                if trades > 0:
                    weight = trades / total_trades
                    weighted_win_rate += report.get("win_rate", 0) * weight
                    weighted_avg_pnl += report.get("avg_pnl", 0) * weight

            return {
                "period": f"last_{lookback_days}_days",
                "total_clients": len(self.memories),
                "total_trades": total_trades,
                "total_pnl": round(total_pnl, 2),
                "weighted_win_rate": round(weighted_win_rate, 3),
                "weighted_avg_pnl": round(weighted_avg_pnl, 2),
                "client_reports": all_reports,
                "timestamp": datetime.now().isoformat()
            }

    def get_top_clients(self, limit: int = 5, metric: str = "total_pnl") -> List[Dict]:
        """Get top performing clients by metric"""
        with self.lock:
            if not self.memories:
                return []

            client_data = []

            for client_id, memory in self.memories.items():
                report = memory.get_performance_report(30)

                client_data.append({
                    "client_id": client_id,
                    "total_pnl": report.get("total_pnl", 0),
                    "win_rate": report.get("win_rate", 0),
                    "trade_count": report.get("trade_count", 0),
                    "profit_factor": report.get("profit_factor", 0)
                })

            # Sort by selected metric
            if metric == "total_pnl":
                client_data.sort(key=lambda x: x["total_pnl"], reverse=True)
            elif metric == "win_rate":
                client_data.sort(key=lambda x: x["win_rate"], reverse=True)
            elif metric == "profit_factor":
                client_data.sort(key=lambda x: x["profit_factor"], reverse=True)

            return client_data[:limit]

# =====================================================
# QUICK TEST/DEMO
# =====================================================
def demo_reward_memory():
    """Demonstrate reward memory functionality"""
    print("=" * 60)
    print("🏆 REWARD MEMORY DB v2.0 - DEMO")
    print("=" * 60)

    # Initialize memory
    memory = RewardMemoryDB()

    print(f"\n📊 Initial State:")
    summary = memory.summary()
    for key, value in summary.items():
        if key not in ["current_streak"]:
            print(f"  {key:20}: {value}")

    # Simulate some trades
    print(f"\n📈 Simulating trades...")

    trades = [
        (12000, "ALLOW"),
        (8000, "ALLOW"),
        (-5000, "ALLOW"),
        (15000, "BLOCK"),
        (20000, "ALLOW"),
        (-3000, "ALLOW"),
        (10000, "ALLOW"),
        (-8000, "BLOCK")
    ]

    for pnl, action in trades:
        memory.add(pnl, action, {"demo": True})

    print(f"  Added {len(trades)} demo trades")

    # Show performance metrics
    print(f"\n📊 Performance Metrics:")

    print(f"  Win Rate (all): {memory.win_rate():.1%}")
    print(f"  Win Rate (last 5): {memory.win_rate(5):.1%}")
    print(f"  Avg PnL (all): ₹{memory.avg_pnl():,.0f}")
    print(f"  Avg PnL (last 5): ₹{memory.avg_pnl(5):,.0f}")
    print(f"  Sharpe Ratio: {memory.sharpe_ratio():.2f}")
    print(f"  Max Drawdown: {memory.max_drawdown():.1%}")

    # Show streak
    streak = memory.streak()
    print(f"  Current Streak: {streak['type']} ({streak['count']})")
    print(f"  Streak PnL: ₹{streak['total_pnl']:+,.0f}")

    # Show performance report
    print(f"\n📈 30-Day Performance Report:")
    report = memory.get_performance_report(30)

    for key, value in report.items():
        if key not in ["current_streak", "period"]:
            if isinstance(value, float):
                if "rate" in key or "ratio" in key or "drawdown" in key:
                    print(f"  {key:20}: {value:.3f}")
                else:
                    print(f"  {key:20}: {value:,.2f}")
            else:
                print(f"  {key:20}: {value}")

    # Show recent trades
    print(f"\n📋 Recent Trades (last 3):")
    recent = memory.get_recent(3)
    for trade in recent:
        timestamp = trade['timestamp']
        if isinstance(timestamp, datetime):
            time_str = timestamp.strftime("%H:%M:%S")
        else:
            time_str = str(timestamp)[11:19]

        print(f"  {time_str} | PnL: ₹{trade['pnl']:+,.0f} | Action: {trade['action']}")

    print("\n" + "=" * 60)
    print("✅ Reward Memory DB Ready")
    print("=" * 60)

# =====================================================
# MAIN EXECUTION
# =====================================================
if __name__ == "__main__":
    # Configure logging
    logging.basicConfig(level=logging.INFO)

    # Run demo
    demo_reward_memory()

    # Usage instructions
    print("\n📚 USAGE:")
    print("""
    # Basic usage
    from reward_memory_db import RewardMemoryDB

    # Initialize
    memory = RewardMemoryDB("mongodb://localhost:27017/", "client_001")

    # Add rewards
    memory.add(15000, "ALLOW", {"symbol": "NIFTY"})
    memory.add(-3000, "BLOCK", {"symbol": "BANKNIFTY"})

    # Get metrics
    win_rate = memory.win_rate()          # Overall win rate
    recent_win_rate = memory.win_rate(10) # Last 10 trades
    avg_pnl = memory.avg_pnl()            # Average PnL
    sharpe = memory.sharpe_ratio()        # Sharpe ratio
    streak = memory.streak()              # Current streak

    # Get performance report
    report = memory.get_performance_report(30)  # 30-day report

    # Get recent trades
    recent = memory.get_recent(20)  # Last 20 trades

    # Multi-client management
    from reward_memory_db import RewardMemoryManager

    manager = RewardMemoryManager()
    manager.add_reward("client_001", 10000, "ALLOW")
    manager.add_reward("client_002", -2000, "BLOCK")

    global_report = manager.get_global_performance(30)
    top_clients = manager.get_top_clients(5, "total_pnl")
    """)