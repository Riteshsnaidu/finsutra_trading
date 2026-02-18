# =====================================================
# GLOBAL AI MANAGER v2.0 - MongoDB Enhanced
# Multi-client coordination with complete MongoDB support
# January 2026
# =====================================================

import json
import os
import threading
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any

try:
    from pymongo import MongoClient, ASCENDING, DESCENDING
    MONGODB_AVAILABLE = True
except ImportError:
    MONGODB_AVAILABLE = False
    print("⚠️ Install: pip install pymongo")

LOG = logging.getLogger(__name__)

class GlobalAIManager:
    """Global AI with full MongoDB support"""

    def __init__(self, connection_string=None):
        self.connection_string = connection_string or os.getenv("MONGODB_URI", "mongodb://localhost:27017/")
        self.client = None
        self.db = None
        self.connected = False
        self.data = {}
        self.lock = threading.Lock()

        # Initialize MongoDB
        if MONGODB_AVAILABLE:
            self.connect()

        # Load data
        self.load_ai()

        LOG.info(f"🌐 Global AI Manager Ready | MongoDB: {self.connected}")

    def connect(self):
        """Establish MongoDB connection"""
        if not MONGODB_AVAILABLE:
            return

        try:
            self.client = MongoClient(self.connection_string, serverSelectionTimeoutMS=5000)
            self.client.admin.command('ping')
            self.db = self.client["global_ai_db"]
            self.connected = True

            # Create indexes
            self._create_indexes()

            LOG.info("✅ Global AI MongoDB Connected")
        except Exception as e:
            LOG.error(f"❌ Global AI MongoDB Failed: {e}")
            self.connected = False

    def _create_indexes(self):
        """Create necessary MongoDB indexes"""
        try:
            self.db.global_stats.create_index([("type", ASCENDING)], unique=True)
            self.db.client_stats.create_index([("client_id", ASCENDING)], unique=True)
            self.db.monthly_stats.create_index([("month", ASCENDING)], unique=True)
            self.db.trade_logs.create_index([("timestamp", DESCENDING)])
        except:
            pass

    def load_ai(self) -> Dict:
        """Load AI data from MongoDB or local file"""
        default = {
            "type": "master_ai",
            "total_trades": 0,
            "total_profit": 0.0,
            "winning_trades": 0,
            "losing_trades": 0,
            "confidence": 0.5,
            "win_rate": 0.5,
            "avg_profit": 0.0,
            "last_updated": None,
            "version": "2.0"
        }

        # Try MongoDB first
        if self.connected:
            try:
                collection = self.db.global_stats
                data = collection.find_one({"type": "master_ai"})
                if data:
                    data.pop('_id', None)
                    default.update(data)
                    LOG.info("✅ Global AI loaded from MongoDB")
                    self.data = default
                    return self.data
            except Exception as e:
                LOG.error(f"Global AI MongoDB load error: {e}")

        # Try local file
        local_file = "data/global_ai_data.json"
        if os.path.exists(local_file):
            try:
                with open(local_file, 'r') as f:
                    loaded = json.load(f)
                    default.update(loaded)
                LOG.info("✅ Global AI loaded from local file")
            except Exception as e:
                LOG.error(f"Global AI file load error: {e}")

        self.data = default
        return self.data

    def save_ai(self):
        """Save AI data to MongoDB and local file"""
        with self.lock:
            self.data['last_updated'] = datetime.now().isoformat()

            # Save to MongoDB
            if self.connected:
                try:
                    collection = self.db.global_stats
                    collection.update_one(
                        {"type": "master_ai"},
                        {"$set": self.data},
                        upsert=True
                    )
                except Exception as e:
                    LOG.error(f"Global AI MongoDB save error: {e}")

            # Always save to local file as backup
            try:
                os.makedirs("data", exist_ok=True)
                with open("data/global_ai_data.json", 'w') as f:
                    json.dump(self.data, f, indent=4)
            except Exception as e:
                LOG.error(f"Global AI file save error: {e}")

    def update_from_trade(self, client_id: str, pnl: float, trade_details=None):
        """Update global AI from a trade"""
        with self.lock:
            # Update basic stats
            self.data['total_trades'] += 1
            self.data['total_profit'] += pnl

            if pnl > 0:
                self.data['winning_trades'] += 1
            else:
                self.data['losing_trades'] += 1

            # Calculate metrics
            total = self.data['total_trades']
            if total > 0:
                self.data['win_rate'] = self.data['winning_trades'] / total
                self.data['avg_profit'] = self.data['total_profit'] / total

                # Update confidence (improved formula)
                conf = 0.5
                conf += (self.data['win_rate'] - 0.5) * 0.3
                conf += min(0.2, self.data['avg_profit'] / 50000)
                conf += 0.05 if pnl > 10000 else -0.02
                self.data['confidence'] = max(0.1, min(0.9, conf))

            # Update client stats in MongoDB
            if self.connected and client_id:
                try:
                    self.db.client_stats.update_one(
                        {"client_id": client_id},
                        {
                            "$inc": {
                                "trades": 1,
                                "profit": pnl,
                                "wins": 1 if pnl > 0 else 0,
                                "losses": 1 if pnl <= 0 else 0
                            },
                            "$set": {"last_trade": datetime.now(), "updated": datetime.now()}
                        },
                        upsert=True
                    )
                except Exception as e:
                    LOG.error(f"Client stats update error: {e}")

            # Update monthly stats in MongoDB
            if self.connected:
                month = datetime.now().strftime("%Y-%m")
                try:
                    self.db.monthly_stats.update_one(
                        {"month": month},
                        {
                            "$inc": {
                                "trades": 1,
                                "profit": pnl
                            },
                            "$set": {"updated": datetime.now()}
                        },
                        upsert=True
                    )
                except Exception as e:
                    LOG.error(f"Monthly stats update error: {e}")

            # Log trade in MongoDB
            if self.connected and trade_details:
                try:
                    log_entry = {
                        "client_id": client_id,
                        "pnl": pnl,
                        "timestamp": datetime.now(),
                        "details": trade_details
                    }
                    self.db.trade_logs.insert_one(log_entry)
                except Exception as e:
                    LOG.error(f"Trade log error: {e}")

            # Save updated AI data
            self.save_ai()

            LOG.info(f"🌐 Global AI Updated | Client: {client_id} | PnL: ₹{pnl:+,.0f} | Conf: {self.data['confidence']:.2f}")

    def calculate_market_sentiment(self, real_vix: float) -> float:
        """Calculate current market sentiment score"""
        if not real_vix:
            return 0.5

        # VIX-based sentiment
        if real_vix < 12:
            return 0.8  # Bullish/calm
        elif real_vix < 18:
            return 0.5  # Neutral
        elif real_vix < 25:
            return 0.3  # Cautious
        else:
            return 0.1  # Bearish/volatile

    def should_allow_entry(self, iv_now: float, iv_prev: float, noise: float, 
                          client_id: str = None, real_vix: float = None, 
                          expiry_str: str = None, atm_premium_pct: float = None) -> bool:
        """Entry decision based on global AI with premium checks"""

        # 1. PREMIUM SPIKE CHECK (if atm_premium_pct available)
        if atm_premium_pct is not None and iv_prev > 0 and atm_premium_pct > iv_prev * 1.15:
            print(f"❌ AI: Premium spike {iv_prev:.1f}% → {atm_premium_pct:.1f}%")
            return False

        # 2. EXPIRY PREMIUM CHECK (if expiry_str available)
        if expiry_str and real_vix and atm_premium_pct is not None:
            expiry_month = expiry_str[2:5] if len(expiry_str) >= 5 else ""

            if expiry_month in ["JAN", "FEB", "MAR"]:
                if expiry_month == "JAN":
                    expected_min, expected_max = 2.5, 3.5
                else:
                    expected_min, expected_max = 3.5, 5.0

                vix_factor = real_vix / 15.0
                expected_min *= vix_factor
                expected_max *= vix_factor

                if atm_premium_pct < expected_min:
                    print(f"❌ AI: Premium {atm_premium_pct:.1f}% too low for {expiry_month}")
                    return False
                elif atm_premium_pct > expected_max:
                    print(f"❌ AI: Premium {atm_premium_pct:.1f}% too high for {expiry_month}")
                    return False

        # 3. NOISE CHECK with market sentiment
        noise_threshold = 0.0018  # Your base threshold

        # Adjust for VIX
        if real_vix:
            if real_vix > 25:
                noise_threshold = 0.0014
            elif real_vix < 12:
                noise_threshold = 0.0022

        # Get AI metrics
        conf = self.data.get('confidence', 0.5)
        win_rate = self.data.get('win_rate', 0.5)

        # Client-specific adjustments
        client_multiplier = 1.0
        if client_id and self.connected:
            try:
                client_data = self.db.client_stats.find_one({"client_id": client_id})
                if client_data:
                    client_wins = client_data.get("wins", 0)
                    client_trades = client_data.get("trades", 1)
                    client_win_rate = client_wins / client_trades if client_trades > 0 else 0.5
                    if client_win_rate > 0.7:
                        client_multiplier = 1.15
                    elif client_win_rate < 0.3:
                        client_multiplier = 0.8
            except:
                pass

        # Market sentiment adjustment
        sentiment_factor = 1.0
        if real_vix:
            market_sentiment = self.calculate_market_sentiment(real_vix)
            sentiment_factor = 0.8 + (market_sentiment * 0.4)

        # Calculate threshold
        multiplier = 0.5 + (conf * 0.5)
        win_bonus = win_rate * 0.2
        threshold = noise_threshold * multiplier * (1 + win_bonus) * client_multiplier * sentiment_factor

        if noise > threshold:
            print(f"❌ AI: Noise {noise*10000:.0f}bps too high (threshold: {threshold*10000:.0f}bps)")
            return False

        # 4. CONFIDENCE CHECK
        if conf < 0.3:
            print(f"❌ AI: Confidence {conf:.2f} too low")
            return False

        # 5. SMART RECENT PERFORMANCE CHECK
        total_trades = self.data.get('total_trades', 0)
        if total_trades >= 5 and self.connected:
            try:
                lookback_days = 7
                cutoff_date = datetime.now() - timedelta(days=lookback_days)

                query = {"timestamp": {"$gte": cutoff_date}}
                if client_id:
                    query["client_id"] = client_id

                recent_trades = self.db.trade_logs.count_documents(query)

                if recent_trades >= 3:  # Minimum 3 recent trades
                    recent_wins = self.db.trade_logs.count_documents({**query, "pnl": {"$gt": 0}})

                    if recent_wins == 0:
                        # If no recent wins but overall confidence is high
                        if conf >= 0.6:
                            print(f"⚠️ AI: Recent 0 wins but confidence high ({conf:.2f}), allowing")
                        else:
                            print(f"❌ AI: Recent 0 wins and confidence low")
                            return False
                    else:
                        recent_win_rate = recent_wins / recent_trades
                        threshold_rate = max(0.25, win_rate * 0.6)

                        if recent_win_rate < threshold_rate:
                            print(f"❌ AI: Recent win rate {recent_win_rate:.1%} too low")
                            return False
                else:
                    print(f"✅ AI: Only {recent_trades} recent trades, allowing entry")
            except Exception as e:
                LOG.error(f"Recent performance check error: {e}")

        # 6. FAR EXPIRY PREMIUM CHECK
        if expiry_str and expiry_str[2:5] in ["FEB", "MAR"] and atm_premium_pct is not None:
            if atm_premium_pct < 2.5:
                print(f"❌ AI: Far expiry premium {atm_premium_pct:.1f}% too low")
                return False

        # 7. MARKET SENTIMENT FINAL CHECK
        if real_vix:
            market_sentiment = self.calculate_market_sentiment(real_vix)
            if market_sentiment < 0.2:
                print(f"⚠️ AI: Market sentiment very low ({market_sentiment:.2f}), being extra cautious")

        print(f"✅ AI: All checks passed for {client_id}")
        return True

    def get_ai_summary(self, client_id: str = None) -> Dict:
        """Get comprehensive AI summary"""
        summary = {
            'confidence': round(self.data.get('confidence', 0.5), 3),
            'win_rate': round(self.data.get('win_rate', 0.5), 3),
            'avg_profit': round(self.data.get('avg_profit', 0.0), 0),
            'total_trades': self.data.get('total_trades', 0),
            'total_profit': round(self.data.get('total_profit', 0.0), 0),
            'last_updated': self.data.get('last_updated'),
            'mongo_connected': self.connected,
            'version': self.data.get('version', '2.0')
        }

        # Add client-specific data if requested
        if client_id:
            summary['client_id'] = client_id

            # Get client stats from MongoDB
            if self.connected:
                try:
                    client_data = self.db.client_stats.find_one({"client_id": client_id})
                    if client_data:
                        summary['client_trades'] = client_data.get('trades', 0)
                        summary['client_profit'] = client_data.get('profit', 0)
                        summary['client_win_rate'] = client_data.get('wins', 0) / max(1, client_data.get('trades', 1))
                        summary['client_last_trade'] = client_data.get('last_trade')
                except:
                    pass

            # Also check local cache
            if 'client_contributions' in self.data and client_id in self.data['client_contributions']:
                client_local = self.data['client_contributions'][client_id]
                summary['client_trades_local'] = client_local.get('trades', 0)
                summary['client_profit_local'] = client_local.get('profit', 0)

        return summary

    def get_monthly_report(self, months: int = 6) -> List[Dict]:
        """Get monthly performance report"""
        if not self.connected:
            return []

        try:
            # Get last N months from MongoDB
            pipeline = [
                {"$sort": {"month": -1}},
                {"$limit": months},
                {"$project": {
                    "month": 1,
                    "trades": 1,
                    "profit": 1,
                    "avg_profit": {"$divide": ["$profit", "$trades"]}
                }}
            ]

            results = list(self.db.monthly_stats.aggregate(pipeline))
            return results
        except Exception as e:
            LOG.error(f"Monthly report error: {e}")
            return []

    def get_top_clients(self, limit: int = 10) -> List[Dict]:
        """Get top performing clients"""
        if not self.connected:
            return []

        try:
            pipeline = [
                {"$sort": {"profit": -1}},
                {"$limit": limit},
                {"$project": {
                    "client_id": 1,
                    "trades": 1,
                    "profit": 1,
                    "wins": 1,
                    "win_rate": {"$divide": ["$wins", "$trades"]},
                    "avg_profit": {"$divide": ["$profit", "$trades"]}
                }}
            ]

            results = list(self.db.client_stats.aggregate(pipeline))
            return results
        except Exception as e:
            LOG.error(f"Top clients error: {e}")
            return []

    def reset_client_stats(self, client_id: str = None):
        """Reset client statistics (for testing)"""
        with self.lock:
            if client_id:
                if self.connected:
                    try:
                        self.db.client_stats.delete_one({"client_id": client_id})
                    except:
                        pass

                # Remove from local data
                if 'client_contributions' in self.data and client_id in self.data['client_contributions']:
                    del self.data['client_contributions'][client_id]
            else:
                # Reset all clients
                if self.connected:
                    try:
                        self.db.client_stats.delete_many({})
                    except:
                        pass

                # Clear local client data
                self.data['client_contributions'] = {}

            self.save_ai()
            LOG.info(f"Reset stats for client: {client_id or 'ALL'}")

# =====================================================
# USAGE EXAMPLE
# =====================================================
if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.INFO)

    # Initialize
    ai = GlobalAIManager()

    print("=" * 60)
    print("🌐 GLOBAL AI MANAGER v2.0")
    print("=" * 60)

    # Show summary
    summary = ai.get_ai_summary()
    for key, value in summary.items():
        print(f"{key:20}: {value}")

    # Test update
    print("\n📈 Testing update...")
    ai.update_from_trade("test_client_001", 15000, {"symbol": "NIFTY", "type": "CALL"})

    # Show updated summary
    updated = ai.get_ai_summary("test_client_001")
    print("\n📊 Updated Summary:")
    for key in ['confidence', 'win_rate', 'total_trades', 'total_profit']:
        print(f"{key:20}: {updated[key]}")

    # Test decision
    print("\n🎯 Testing decision...")
    decision = ai.should_allow_entry(
        iv_now=16.5, 
        iv_prev=15.2, 
        noise=0.0018, 
        client_id="test_client_001",
        real_vix=13.5,
        expiry_str="NIFTY24FEB26F",
        atm_premium_pct=4.2
    )
    print(f"Allow Entry: {'✅ YES' if decision else '❌ NO'}")

    print("\n" + "=" * 60)
    print("✅ Global AI Manager Ready")
    print("=" * 60)