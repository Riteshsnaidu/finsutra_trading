# =====================================================
# CONFIDENCE TRACKER v2.0 - MongoDB Enhanced
# Advanced confidence tracking with persistence
# January 2026
# =====================================================

import json
import os
import logging
from datetime import datetime, timedelta
from threading import Lock
from typing import Dict, List, Optional, Tuple
import numpy as np

try:
    from pymongo import MongoClient, ASCENDING, DESCENDING
    MONGODB_AVAILABLE = True
except ImportError:
    MONGODB_AVAILABLE = False

LOG = logging.getLogger(__name__)

class ConfidenceTracker:
    """Advanced confidence tracker with MongoDB support"""

    def __init__(self, mongo_uri: str = None, client_id: str = "global"):
        self.mongo_uri = mongo_uri or os.getenv("MONGODB_URI", "mongodb://localhost:27017/")
        self.client_id = client_id
        self.lock = Lock()

        # Confidence value (0.0 to 1.0)
        self.value = 0.5

        # History tracking
        self.history: List[Dict] = []
        self.max_history = 100

        # Performance metrics
        self.metrics = {
            "update_count": 0,
            "last_update": None,
            "avg_update_interval": 0,
            "volatility": 0.0
        }

        # MongoDB connection
        self.client = None
        self.db = None
        self.connected = False

        # Initialize
        self._init_mongo()
        self.load()

        LOG.info(f"✅ Confidence Tracker initialized for {client_id} | MongoDB: {self.connected}")

    def _init_mongo(self):
        """Initialize MongoDB connection"""
        if not MONGODB_AVAILABLE:
            LOG.warning("MongoDB driver not available")
            return

        try:
            self.client = MongoClient(self.mongo_uri, serverSelectionTimeoutMS=5000)
            self.client.admin.command('ping')
            self.db = self.client["confidence_db"]
            self.connected = True

            # Create indexes
            self._create_indexes()

        except Exception as e:
            LOG.warning(f"MongoDB connection failed: {e}")
            self.connected = False

    def _create_indexes(self):
        """Create MongoDB indexes"""
        try:
            self.db.confidence_data.create_index([
                ("client_id", ASCENDING),
                ("timestamp", DESCENDING)
            ])
            self.db.confidence_summary.create_index([("client_id", ASCENDING)], unique=True)
        except:
            pass

    def load(self):
        """Load confidence from MongoDB or local file"""
        # Try MongoDB first
        if self.connected:
            try:
                # Load latest confidence value
                latest = self.db.confidence_data.find_one(
                    {"client_id": self.client_id},
                    sort=[("timestamp", DESCENDING)]
                )

                if latest:
                    self.value = float(latest.get("confidence", 0.5))
                    self.metrics["last_update"] = latest.get("timestamp")

                    # Load recent history
                    cursor = self.db.confidence_data.find(
                        {"client_id": self.client_id}
                    ).sort("timestamp", DESCENDING).limit(self.max_history)

                    self.history = []
                    for doc in cursor:
                        self.history.append({
                            "confidence": doc.get("confidence", 0.5),
                            "timestamp": doc.get("timestamp"),
                            "pnl": doc.get("pnl", 0),
                            "reason": doc.get("reason", "update")
                        })

                    self.history.reverse()  # Oldest first

                    # Load metrics
                    summary = self.db.confidence_summary.find_one({"client_id": self.client_id})
                    if summary:
                        self.metrics.update(summary.get("metrics", {}))

                    LOG.info(f"Loaded confidence {self.value:.3f} from MongoDB for {self.client_id}")
                    return
            except Exception as e:
                LOG.error(f"MongoDB load error: {e}")

        # Fallback to local file
        self._load_from_file()

    def _load_from_file(self):
        """Load confidence from local JSON file"""
        file_path = f"data/confidence_{self.client_id}.json"
        try:
            os.makedirs("data", exist_ok=True)
            if os.path.exists(file_path):
                with open(file_path, "r") as f:
                    data = json.load(f)

                self.value = float(data.get("confidence", 0.5))
                self.history = data.get("history", [])[-self.max_history:]
                self.metrics = data.get("metrics", self.metrics)

                LOG.info(f"Loaded confidence {self.value:.3f} from file for {self.client_id}")
            else:
                self.save()
        except Exception as e:
            LOG.error(f"File load error: {e}")
            self.value = 0.5

    def save(self):
        """Save confidence to MongoDB and local file"""
        with self.lock:
            # Update metrics
            now = datetime.now()
            self.metrics["update_count"] += 1
            self.metrics["last_update"] = now

            # Calculate volatility from recent history
            if len(self.history) >= 10:
                recent_conf = [h["confidence"] for h in self.history[-10:]]
                self.metrics["volatility"] = float(np.std(recent_conf))

            # Save to MongoDB
            if self.connected:
                try:
                    # Save data point
                    data_point = {
                        "client_id": self.client_id,
                        "confidence": self.value,
                        "timestamp": now,
                        "history_length": len(self.history)
                    }
                    self.db.confidence_data.insert_one(data_point)

                    # Update summary
                    self.db.confidence_summary.update_one(
                        {"client_id": self.client_id},
                        {"$set": {
                            "confidence": self.value,
                            "metrics": self.metrics,
                            "last_updated": now
                        }},
                        upsert=True
                    )

                    # Trim old data (keep last 1000 entries)
                    count = self.db.confidence_data.count_documents({"client_id": self.client_id})
                    if count > 1000:
                        oldest = self.db.confidence_data.find(
                            {"client_id": self.client_id}
                        ).sort("timestamp", ASCENDING).limit(count - 1000)

                        ids_to_delete = [doc["_id"] for doc in oldest]
                        self.db.confidence_data.delete_many({"_id": {"$in": ids_to_delete}})

                except Exception as e:
                    LOG.error(f"MongoDB save error: {e}")
                    self.connected = False

            # Always save to local file
            self._save_to_file()

    def _save_to_file(self):
        """Save confidence to local JSON file"""
        file_path = f"data/confidence_{self.client_id}.json"
        try:
            data = {
                "client_id": self.client_id,
                "confidence": self.value,
                "history": self.history[-self.max_history:],
                "metrics": self.metrics,
                "last_saved": datetime.now().isoformat()
            }

            os.makedirs("data", exist_ok=True)
            with open(file_path, "w") as f:
                json.dump(data, f, indent=2)

        except Exception as e:
            LOG.error(f"File save error: {e}")

    def update(self, pnl: float, metadata: Dict = None):
        """
        Update confidence based on trade PnL

        Args:
            pnl: Profit/Loss from trade
            metadata: Additional trade metadata (optional)
        """
        with self.lock:
            # Store old value
            old_value = self.value

            # Calculate base change
            if pnl > 0:
                # Profit increases confidence
                base_change = 0.04

                # Larger profits = larger increase
                profit_ratio = min(abs(pnl) / 10000, 2.0)  # Cap at 2x
                base_change *= profit_ratio

                # Winning streak bonus
                if self._is_winning_streak():
                    base_change *= 1.5

            else:
                # Loss decreases confidence
                base_change = -0.06

                # Larger losses = larger decrease
                loss_ratio = min(abs(pnl) / 10000, 2.0)
                base_change *= loss_ratio

                # Losing streak penalty
                if self._is_losing_streak():
                    base_change *= 1.5

            # Volatility adjustment
            volatility = self.metrics.get("volatility", 0.1)
            if volatility > 0.15:  # High volatility
                base_change *= 0.7  # Smaller changes in volatile markets
            elif volatility < 0.05:  # Low volatility
                base_change *= 1.3  # Larger changes in stable markets

            # Apply change with bounds
            self.value = max(0.05, min(0.95, self.value + base_change))

            # Add to history
            history_entry = {
                "confidence": self.value,
                "old_confidence": old_value,
                "change": base_change,
                "pnl": pnl,
                "timestamp": datetime.now().isoformat(),
                "reason": "trade_update",
                "metadata": metadata or {}
            }

            self.history.append(history_entry)

            # Keep history size limited
            if len(self.history) > self.max_history:
                self.history = self.history[-self.max_history:]

            # Save updated confidence
            self.save()

            LOG.debug(
                f"Confidence updated: {old_value:.3f} → {self.value:.3f} "
                f"(Δ: {base_change:+.3f}) | PnL: ₹{pnl:+,.0f}"
            )

    def _is_winning_streak(self, lookback: int = 5) -> bool:
        """Check if recent history shows winning streak"""
        if len(self.history) < lookback:
            return False

        recent = self.history[-lookback:]
        wins = sum(1 for h in recent if h.get("pnl", 0) > 0)
        return wins == lookback

    def _is_losing_streak(self, lookback: int = 5) -> bool:
        """Check if recent history shows losing streak"""
        if len(self.history) < lookback:
            return False

        recent = self.history[-lookback:]
        losses = sum(1 for h in recent if h.get("pnl", 0) <= 0)
        return losses == lookback

    def adjust(self, amount: float, reason: str = "manual_adjustment", metadata: Dict = None):
        """
        Manually adjust confidence

        Args:
            amount: Adjustment amount (-0.1 to 0.1 recommended)
            reason: Reason for adjustment
            metadata: Additional metadata
        """
        with self.lock:
            old_value = self.value

            # Apply bounds
            amount = max(-0.2, min(0.2, amount))
            self.value = max(0.05, min(0.95, self.value + amount))

            # Add to history
            history_entry = {
                "confidence": self.value,
                "old_confidence": old_value,
                "change": amount,
                "pnl": 0,
                "timestamp": datetime.now().isoformat(),
                "reason": reason,
                "metadata": metadata or {}
            }

            self.history.append(history_entry)
            self.save()

            LOG.info(
                f"Confidence manually adjusted: {old_value:.3f} → {self.value:.3f} "
                f"(Δ: {amount:+.3f}) | Reason: {reason}"
            )

    def get(self) -> float:
        """Get current confidence value"""
        with self.lock:
            return round(self.value, 3)

    def get_history(self, limit: int = 20) -> List[Dict]:
        """Get confidence history"""
        with self.lock:
            return self.history[-limit:] if self.history else []

    def get_metrics(self) -> Dict:
        """Get confidence metrics"""
        with self.lock:
            return self.metrics.copy()

    def get_summary(self) -> Dict:
        """Get comprehensive summary"""
        with self.lock:
            # Calculate additional metrics
            recent_changes = []
            if len(self.history) >= 5:
                recent_changes = [h["change"] for h in self.history[-5:]]

            summary = {
                "client_id": self.client_id,
                "confidence": round(self.value, 3),
                "metrics": self.metrics.copy(),
                "recent_trend": self._calculate_trend(),
                "avg_recent_change": round(np.mean(recent_changes), 4) if recent_changes else 0,
                "history_length": len(self.history),
                "mongo_connected": self.connected,
                "last_updated": self.metrics.get("last_update")
            }

            return summary

    def _calculate_trend(self, lookback: int = 10) -> str:
        """Calculate confidence trend"""
        if len(self.history) < lookback:
            return "neutral"

        recent = self.history[-lookback:]
        changes = [h["change"] for h in recent]

        avg_change = np.mean(changes)

        if avg_change > 0.01:
            return "rising"
        elif avg_change < -0.01:
            return "falling"
        else:
            return "stable"

    def reset(self, value: float = 0.5):
        """Reset confidence to specified value"""
        with self.lock:
            old_value = self.value
            self.value = max(0.05, min(0.95, value))

            history_entry = {
                "confidence": self.value,
                "old_confidence": old_value,
                "change": self.value - old_value,
                "pnl": 0,
                "timestamp": datetime.now().isoformat(),
                "reason": "reset",
                "metadata": {"old_value": old_value}
            }

            self.history.append(history_entry)
            self.save()

            LOG.info(f"Confidence reset: {old_value:.3f} → {self.value:.3f}")

# =====================================================
# CONFIDENCE MANAGER (Multi-client)
# =====================================================
class ConfidenceManager:
    """Manager for multiple confidence trackers"""

    def __init__(self, mongo_uri: str = None):
        self.mongo_uri = mongo_uri
        self.trackers: Dict[str, ConfidenceTracker] = {}
        self.lock = Lock()

        LOG.info(f"✅ Confidence Manager initialized")

    def get_tracker(self, client_id: str = "global") -> ConfidenceTracker:
        """Get or create confidence tracker for client"""
        with self.lock:
            if client_id not in self.trackers:
                self.trackers[client_id] = ConfidenceTracker(self.mongo_uri, client_id)

            return self.trackers[client_id]

    def update(self, client_id: str, pnl: float, metadata: Dict = None):
        """Update confidence for specific client"""
        tracker = self.get_tracker(client_id)
        tracker.update(pnl, metadata)

    def get_global_confidence(self) -> float:
        """Get average confidence across all clients"""
        with self.lock:
            if not self.trackers:
                return 0.5

            confidences = [t.get() for t in self.trackers.values()]
            return round(np.mean(confidences), 3)

    def get_all_summaries(self) -> Dict[str, Dict]:
        """Get summaries for all trackers"""
        with self.lock:
            summaries = {}
            for client_id, tracker in self.trackers.items():
                summaries[client_id] = tracker.get_summary()

            return summaries

# =====================================================
# QUICK TEST/DEMO
# =====================================================
def demo_confidence_tracker():
    """Demonstrate confidence tracker functionality"""
    print("=" * 60)
    print("🎯 CONFIDENCE TRACKER v2.0 - DEMO")
    print("=" * 60)

    # Initialize tracker
    tracker = ConfidenceTracker()

    print(f"\n📊 Initial State:")
    summary = tracker.get_summary()
    print(f"  Confidence: {summary['confidence']}")
    print(f"  MongoDB: {'✅ Connected' if summary['mongo_connected'] else '❌ Local Only'}")
    print(f"  History: {summary['history_length']} entries")

    # Simulate updates
    print(f"\n📈 Simulating updates...")

    # Winning trades
    tracker.update(12000, {"symbol": "NIFTY", "type": "CALL"})
    tracker.update(8000, {"symbol": "BANKNIFTY", "type": "PUT"})
    tracker.update(15000, {"symbol": "NIFTY", "type": "CALL"})

    print(f"  After 3 wins: {tracker.get():.3f}")

    # Losing trade
    tracker.update(-5000, {"symbol": "BANKNIFTY", "type": "CALL"})
    print(f"  After 1 loss: {tracker.get():.3f}")

    # Manual adjustment
    tracker.adjust(0.1, "market_regime_change", {"regime": "bullish"})
    print(f"  After manual adjustment: {tracker.get():.3f}")

    # Show final summary
    print(f"\n📊 Final Summary:")
    final_summary = tracker.get_summary()

    for key, value in final_summary.items():
        if key not in ["metrics", "client_id"]:
            if isinstance(value, float):
                print(f"  {key:20}: {value:.3f}")
            else:
                print(f"  {key:20}: {value}")

    print(f"\n📈 Recent History (last 3):")
    history = tracker.get_history(3)
    for entry in history:
        print(f"  {entry['timestamp'][11:19]} | "
              f"{entry['old_confidence']:.3f}→{entry['confidence']:.3f} | "
              f"PnL: ₹{entry['pnl']:+,.0f}")

    print("\n" + "=" * 60)
    print("✅ Confidence Tracker Ready")
    print("=" * 60)

# =====================================================
# MAIN EXECUTION
# =====================================================
if __name__ == "__main__":
    # Configure logging
    logging.basicConfig(level=logging.INFO)

    # Run demo
    demo_confidence_tracker()

    # Usage instructions
    print("\n📚 USAGE:")
    print("""
    # Basic usage
    from confidence_tracker import ConfidenceTracker

    # Initialize
    tracker = ConfidenceTracker("mongodb://localhost:27017/", "client_001")

    # Update after trade
    tracker.update(15000, {"symbol": "NIFTY"})
    tracker.update(-3000, {"symbol": "BANKNIFTY"})

    # Get current confidence
    confidence = tracker.get()  # e.g., 0.65

    # Get summary
    summary = tracker.get_summary()

    # Manual adjustment
    tracker.adjust(0.05, "market_condition", {"volatility": "high"})

    # Multi-client management
    from confidence_tracker import ConfidenceManager

    manager = ConfidenceManager()
    manager.update("client_001", 10000)
    manager.update("client_002", -2000)

    global_conf = manager.get_global_confidence()
    all_summaries = manager.get_all_summaries()
    """)