#!/usr/bin/env python3
"""
FINSUTRA v4.0 MULTI-CLIENT TRADING ENGINE - PRODUCTION READY
✅ Master Bot Exact Logic + Multi-Client + MongoDB + Auto Reports + Health Monitoring
✅ Budget Sunday 2026 (1 Feb 2026) Support
"""

import os
import json
import time
import threading
import logging
import pyotp
import requests
import smtplib
import hashlib
import sys
import traceback
import psutil
from datetime import datetime, timedelta, date, timezone
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
from threading import Lock, RLock
import random

# ====================== LOAD ENVIRONMENT VARIABLES ======================
from dotenv import load_dotenv

load_dotenv()  # Load environment variables from .env file
# ====================== END ENVIRONMENT LOADING ======================

# ====================== DEPENDENCY CHECK ======================
try:
    from pymongo import MongoClient
    from pymongo.errors import ConnectionFailure
    MONGODB_AVAILABLE = True
except ImportError:
    MONGODB_AVAILABLE = False
    print("ℹ️  pymongo not installed. MongoDB support disabled.")

try:
    from NorenRestApiPy.NorenApi import NorenApi
    SHOONYA_AVAILABLE = True
except ImportError:
    SHOONYA_AVAILABLE = False
    NorenApi = None
    print("❌ NorenApi not available. Install with: pip install NorenRestApiPy")


# ====================== LOGGING SETUP ======================
def setup_logging():
    """Setup comprehensive logging"""
    logs_dir = Path("logs")
    logs_dir.mkdir(exist_ok=True)

    log_file = logs_dir / f"engine_{datetime.now().strftime('%Y%m%d')}.log"

    logging.basicConfig(
        level=logging.INFO, 
        format='%(asctime)s | %(levelname)-8s | %(name)-20s | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S',
        handlers=[
            logging.FileHandler(log_file, encoding='utf-8'),
            logging.StreamHandler(sys.stdout)
        ])

    # Reduce noise from libraries
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    logging.getLogger('pymongo').setLevel(logging.WARNING)

    return logging.getLogger(__name__)


LOG = setup_logging()

# ====================== TIME & HOLIDAYS ======================
IST = timezone(timedelta(hours=5, minutes=30))


def now_ist():
    """Get current IST time"""
    return datetime.now(IST)


def load_holidays():
    """Load trading holidays - REMOVE 2026-02-01"""
    holidays = set()

    # NSE Holidays 2024-2026
    default_holidays = [
        # 2024
        "2024-01-26",
        "2024-03-08",
        "2024-03-25",
        "2024-03-29",
        "2024-04-11",
        "2024-04-17",
        "2024-05-01",
        "2024-05-20",
        "2024-06-17",
        "2024-07-17",
        "2024-08-15",
        "2024-08-26",
        "2024-10-02",
        "2024-11-01",
        "2024-11-15",
        "2024-12-25",
        # 2025
        "2025-01-26",
        "2025-03-14",
        "2025-03-31",
        "2025-04-18",
        "2025-04-30",
        "2025-05-12",
        "2025-06-06",
        "2025-08-15",
        "2025-08-27",
        "2025-10-02",
        "2025-10-21",
        "2025-11-10",
        "2025-12-25",
        # 2026
        "2026-01-26",
        "2026-03-14",
        "2026-03-31",
        # "2026-02-01",  # ❌ REMOVE THIS - Budget Sunday
        "2026-04-18",
        "2026-04-30",
        "2026-05-12",
        "2026-06-06",
        "2026-08-15",
        "2026-08-27",
        "2026-10-02",
        "2026-10-21",
        "2026-11-10",
        "2026-12-25"
    ]

    env_holidays = os.getenv("HOLIDAYS", "")
    holiday_list = [d.strip() for d in env_holidays.split(",")
                    ] if env_holidays else default_holidays

    for d in holiday_list:
        if d:
            try:
                # Skip 2026-02-01 if present
                if d == "2026-02-01":
                    LOG.info("Skipping 2026-02-01 from holidays (Budget Sunday)")
                    continue
                holidays.add(date.fromisoformat(d))
            except ValueError:
                LOG.warning(f"Invalid holiday date format: {d}")

    LOG.info(f"Loaded {len(holidays)} trading holidays")
    return holidays

HOLIDAYS = load_holidays()


def is_trading_day(check_date: date = None) -> bool:
    """Check if date is a trading day - UPDATED FOR BUDGET SUNDAY 2026"""
    if check_date is None:
        check_date = now_ist().date()

    # ✅ BUDGET SUNDAY 2026 EXCEPTION: 1 February 2026
    if check_date == date(2026, 2, 1):
        LOG.info("✅ BUDGET SUNDAY 2026 - Trading allowed")
        return True

    # Weekend check
    if check_date.weekday() >= 5:
        return False

    # Holiday check
    if check_date in HOLIDAYS:
        return False

    return True


def is_market_open() -> bool:
    """Check if market is currently open for trading - BUDGET SUNDAY 2026 FIX"""
    now = now_ist()
    current_time = now.time()

    # Budget Sunday 2026 - normal market hours
    if now.date() == date(2026, 2, 1):
        LOG.info("Budget Sunday 2026 - Special trading session")
        market_start = datetime.strptime('09:15', '%H:%M').time()
        market_end = datetime.strptime('15:30', '%H:%M').time()

        # Time check
        if current_time < market_start or current_time > market_end:
            return False

        # 2-minute delay after market open
        market_open_time = now.replace(hour=9, minute=15, second=0, microsecond=0)
        if now < market_open_time + timedelta(minutes=2):
            return False

        # Skip holiday check for budget Sunday
        return True

    # Normal days
    market_start = datetime.strptime('09:15', '%H:%M').time()
    market_end = datetime.strptime('15:30', '%H:%M').time()

    # Time check
    if current_time < market_start or current_time > market_end:
        return False

    # 2-minute delay after market open
    market_open_time = now.replace(hour=9, minute=15, second=0, microsecond=0)
    if now < market_open_time + timedelta(minutes=2):
        return False

    # Trading day check
    if not is_trading_day(now.date()):
        return False

    return True

# ====================== EMAIL SYSTEM ======================
class EmailManager:
    """Email notification manager"""

    def __init__(self):
        self.sender = os.getenv("EMAIL_SENDER", "")
        self.password = os.getenv("EMAIL_PASSWORD", "")
        self.admin_email = os.getenv("ADMIN_EMAIL", "")
        self.enabled = bool(self.sender and self.password)

        if self.enabled:
            LOG.info("✅ Email notifications enabled")
        else:
            LOG.warning(
                "⚠️  Email notifications disabled - set EMAIL_SENDER and EMAIL_PASSWORD"
            )

    def send_email(self,
                   to: str,
                   subject: str,
                   body: str,
                   html: bool = False) -> bool:
        """Send email"""
        if not self.enabled or not to:
            return False

        try:
            msg = MIMEMultipart('alternative')
            msg['From'] = self.sender
            msg['To'] = to
            msg['Subject'] = f"[FINSUTRA] {subject}"

            if html:
                msg.attach(MIMEText(body, 'html'))
            else:
                msg.attach(MIMEText(body, 'plain', 'utf-8'))

            with smtplib.SMTP('smtp.gmail.com', 587) as server:
                server.starttls()
                server.login(self.sender, self.password.strip())
                server.send_message(msg)

            LOG.debug(f"Email sent to {to}: {subject}")
            return True

        except Exception as e:
            LOG.error(f"Failed to send email to {to}: {e}")
            return False

    def send_admin_alert(self, client_name: str, action: str, details: str):
        """Send alert to admin"""
        if not self.admin_email:
            return

        subject = f"{client_name} - {action}"
        body = f"""
🔔 FINSUTRA ALERT
{'═' * 50}

🕐 Time: {now_ist().strftime('%d %b %Y, %H:%M:%S IST')}
👤 Client: {client_name}
📋 Action: {action}

{'═' * 50}
📊 Details:
{details}

{'═' * 50}
📍 Quick Actions:
• Dashboard: Check client status
• Shoonya: Verify orders
• Contact: {client_name}

{'═' * 50}
🔒 Automated Alert | FINSUTRA v4.0
"""
        self.send_email(self.admin_email, subject, body)

    def send_client_report(self, client_name: str, client_email: str,
                           month: str, stats: Dict) -> bool:
        """Send monthly report to client"""
        if not client_email:
            return False

        subject = f"Monthly Trading Report - {month}"

        # HTML email with better formatting
        html_body = f"""
<!DOCTYPE html>
<html>
<head>
    <style>
        body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
        .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
        .header {{ background: #4CAF50; color: white; padding: 20px; text-align: center; border-radius: 5px 5px 0 0; }}
        .content {{ background: #f9f9f9; padding: 20px; border: 1px solid #ddd; }}
        .stats {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; margin: 20px 0; }}
        .stat-item {{ background: white; padding: 15px; border-radius: 5px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
        .profit {{ color: #4CAF50; font-weight: bold; }}
        .loss {{ color: #f44336; font-weight: bold; }}
        .footer {{ margin-top: 20px; padding-top: 20px; border-top: 1px solid #ddd; color: #666; font-size: 12px; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h2>📊 FINSUTRA Monthly Report</h2>
            <p>{month}</p>
        </div>

        <div class="content">
            <p>Dear <strong>{client_name}</strong>,</p>

            <p>Here is your trading performance summary for {month}:</p>

            <div class="stats">
                <div class="stat-item">
                    <h4>Total P&L</h4>
                    <p class="{ 'profit' if stats['total_pnl'] >= 0 else 'loss' }">
                        ₹{stats['total_pnl']:+,.2f}
                    </p>
                </div>

                <div class="stat-item">
                    <h4>Total Trades</h4>
                    <p>{stats['trades']}</p>
                </div>

                <div class="stat-item">
                    <h4>Win Rate</h4>
                    <p>{stats['win_rate']:.1%}</p>
                </div>

                <div class="stat-item">
                    <h4>Average P&L</h4>
                    <p class="{ 'profit' if stats['avg_pnl'] >= 0 else 'loss' }">
                        ₹{stats['avg_pnl']:+,.0f}
                    </p>
                </div>

                <div class="stat-item">
                    <h4>Best Trade</h4>
                    <p class="profit">₹{stats['best_trade']:+,.0f}</p>
                </div>

                <div class="stat-item">
                    <h4>Worst Trade</h4>
                    <p class="loss">₹{stats['worst_trade']:+,.0f}</p>
                </div>
            </div>

            <p>Your capital is managed with strict risk controls and AI-powered decisions.</p>

            <p><strong>Key Highlights:</strong></p>
            <ul>
                <li>AI Confidence: {stats['ai_confidence']:.1%}</li>
                <li>Risk per trade: {stats['risk_percent']}% of margin</li>
                <li>Strategy: Iron Butterfly (XX50)</li>
            </ul>

            <p>For detailed statements or queries, contact your relationship manager.</p>
        </div>

        <div class="footer">
            <p>This is an automated report generated by FINSUTRA v4.0 Multi-Client Engine.</p>
            <p>© {datetime.now().year} FINSUTRA Trading Systems. All rights reserved.</p>
        </div>
    </div>
</body>
</html>
"""

        return self.send_email(client_email, subject, html_body, html=True)


email_manager = EmailManager()


# ====================== MONGODB MANAGER ======================
class MongoDBManager:
    """MongoDB database manager with JSON fallback"""

    def __init__(self):
        self.uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017/")
        self.client = None
        self.db = None
        self.connected = False
        self.lock = Lock()

        if MONGODB_AVAILABLE:
            self.connect()
        else:
            LOG.warning("MongoDB support disabled - using JSON files only")

    def connect(self):
        """Connect to MongoDB"""
        try:
            self.client = MongoClient(self.uri,
                                      serverSelectionTimeoutMS=5000,
                                      connectTimeoutMS=5000,
                                      socketTimeoutMS=5000)

            # Test connection
            self.client.server_info()
            self.db = self.client["finsutra_production"]
            self.connected = True

            LOG.info("✅ MongoDB connected successfully")

            # Create indexes
            self._create_indexes()

        except ConnectionFailure as e:
            LOG.warning(f"MongoDB connection failed: {e}")
            self.connected = False
        except Exception as e:
            LOG.error(f"MongoDB error: {e}")
            self.connected = False

    def _create_indexes(self):
        """Create database indexes"""
        try:
            self.db.client_states.create_index([("client_id", 1)], unique=True)
            self.db.trades.create_index([("client_id", 1), ("timestamp", -1)])
            self.db.trades.create_index([("date", 1)])
            self.db.system_logs.create_index([("timestamp", -1)])
            LOG.debug("Database indexes created")
        except:
            pass

    def save_client_state(self, client_id: str, state: Dict):
        """Save client state to MongoDB or JSON"""
        with self.lock:
            # Convert datetime objects to ISO strings
            state_copy = state.copy()
            for key, value in state_copy.items():
                if isinstance(value, datetime):
                    state_copy[key] = value.isoformat()

            state_copy['client_id'] = client_id
            state_copy['updated_at'] = now_ist().isoformat()

            # Save to MongoDB if connected
            if self.connected:
                try:
                    self.db.client_states.update_one({"client_id": client_id},
                                                     {"$set": state_copy},
                                                     upsert=True)
                    return
                except Exception as e:
                    LOG.error(f"MongoDB save failed: {e}")

            # Fallback to JSON
            self._save_json_state(client_id, state_copy)

    def load_client_state(self, client_id: str) -> Dict:
        """Load client state from MongoDB or JSON"""
        with self.lock:
            # Try MongoDB first
            if self.connected:
                try:
                    data = self.db.client_states.find_one(
                        {"client_id": client_id})
                    if data:
                        data.pop('_id', None)
                        return data
                except Exception as e:
                    LOG.error(f"MongoDB load failed: {e}")

            # Fallback to JSON
            return self._load_json_state(client_id)

    def save_trade(self, trade_data: Dict):
        """Save trade record"""
        with self.lock:
            trade_data['timestamp'] = now_ist().isoformat()
            # ✅ YE NAYI LINE ADD KARO:
            trade_data['date'] = now_ist().date().isoformat()
            # Baaki code...

            if self.connected:
                try:
                    self.db.trades.insert_one(trade_data)
                except:
                    pass

            # Also save to JSON backup
            self._save_json_trade(trade_data)

    def get_monthly_stats(self, client_id: str, year_month: str) -> Dict:
        """Get monthly statistics for client"""
        with self.lock:
            if self.connected:
                try:
                    # Parse year_month (format: "2024-01")
                    year, month = map(int, year_month.split('-'))

                    # Calculate date range
                    start_date = date(year, month, 1)
                    if month == 12:
                        end_date = date(year + 1, 1, 1)
                    else:
                        end_date = date(year, month + 1, 1)

                    pipeline = [{
                        "$match": {
                            "client_id": client_id,
                            "date": {
                                "$gte": start_date.isoformat(),
                                "$lt": end_date.isoformat()
                            }
                        }
                    }, {
                        "$group": {
                            "_id": None,
                            "total_pnl": {
                                "$sum": "$pnl"
                            },
                            "trades": {
                                "$sum": 1
                            },
                            "winning_trades": {
                                "$sum": {
                                    "$cond": [{
                                        "$gt": ["$pnl", 0]
                                    }, 1, 0]
                                }
                            },
                            "best_trade": {
                                "$max": "$pnl"
                            },
                            "worst_trade": {
                                "$min": "$pnl"
                            }
                        }
                    }]

                    result = list(self.db.trades.aggregate(pipeline))

                    if result:
                        stats = result[0]
                        return {
                            "total_pnl":
                            stats.get("total_pnl", 0.0),
                            "trades":
                            stats.get("trades", 0),
                            "winning_trades":
                            stats.get("winning_trades", 0),
                            "win_rate":
                            stats.get("winning_trades", 0) /
                            stats.get("trades", 1),
                            "best_trade":
                            stats.get("best_trade", 0.0),
                            "worst_trade":
                            stats.get("worst_trade", 0.0),
                            "avg_pnl":
                            stats.get("total_pnl", 0.0) /
                            max(stats.get("trades", 1), 1)
                        }
                except Exception as e:
                    LOG.error(f"MongoDB stats error: {e}")

            # Fallback: calculate from JSON files
            return self._get_json_monthly_stats(client_id, year_month)

    def log_system_event(self,
                         event_type: str,
                         message: str,
                         data: Dict = None):
        """Log system event"""
        if self.connected:
            try:
                self.db.system_logs.insert_one({
                    "timestamp":
                    now_ist().isoformat(),
                    "event_type":
                    event_type,
                    "message":
                    message,
                    "data":
                    data or {}
                })
            except:
                pass

    # JSON Fallback Methods
    def _save_json_state(self, client_id: str, state: Dict):
        """Save state to JSON file"""
        try:
            client_dir = Path("clients") / client_id
            client_dir.mkdir(parents=True, exist_ok=True)

            state_file = client_dir / "state.json"
            with open(state_file, 'w') as f:
                json.dump(state, f, indent=4)
        except Exception as e:
            LOG.error(f"JSON save failed for {client_id}: {e}")

    def _load_json_state(self, client_id: str) -> Dict:
        """Load state from JSON file"""
        try:
            state_file = Path("clients") / client_id / "state.json"
            if state_file.exists():
                with open(state_file, 'r') as f:
                    return json.load(f)
        except:
            pass
        return {}

    def _save_json_trade(self, trade_data: Dict):
        """Save trade to JSON file"""
        try:
            client_id = trade_data.get("client_id", "unknown")
            trades_dir = Path("trades") / client_id
            trades_dir.mkdir(parents=True, exist_ok=True)

            # Save by month for organization
            month = trade_data.get("date", "").split("-")[:2]
            if len(month) == 2:
                month_file = trades_dir / f"{month[0]}_{month[1]}.json"

                # Load existing trades
                trades = []
                if month_file.exists():
                    with open(month_file, 'r') as f:
                        trades = json.load(f)

                # Append new trade
                trades.append(trade_data)

                # Save back
                with open(month_file, 'w') as f:
                    json.dump(trades, f, indent=4)
        except:
            pass

    def _get_json_monthly_stats(self, client_id: str, year_month: str) -> Dict:
        """Get monthly stats from JSON files"""
        try:
            trades_file = Path(
                "trades") / client_id / f"{year_month.replace('-', '_')}.json"

            if trades_file.exists():
                with open(trades_file, 'r') as f:
                    trades = json.load(f)

                if trades:
                    total_pnl = sum(t.get("pnl", 0) for t in trades)
                    winning_trades = sum(1 for t in trades
                                         if t.get("pnl", 0) > 0)

                    return {
                        "total_pnl": total_pnl,
                        "trades": len(trades),
                        "winning_trades": winning_trades,
                        "win_rate":
                        winning_trades / len(trades) if trades else 0,
                        "best_trade": max(t.get("pnl", 0) for t in trades),
                        "worst_trade": min(t.get("pnl", 0) for t in trades),
                        "avg_pnl": total_pnl / len(trades) if trades else 0
                    }
        except:
            pass

        return {
            "total_pnl": 0.0,
            "trades": 0,
            "winning_trades": 0,
            "win_rate": 0.0,
            "best_trade": 0.0,
            "worst_trade": 0.0,
            "avg_pnl": 0.0
        }


mongo_manager = MongoDBManager()

# ====================== GLOBAL AI MANAGER ======================
import json
import os
from threading import RLock
from datetime import datetime
from typing import Dict, List, Optional
import logging

LOG = logging.getLogger(__name__)

class GlobalAIManager:
    """Global AI that learns from all clients"""

    def __init__(self):
        self.ai_file = "global_ai_state.json"
        self.data = self._load_data()
        self.lock = RLock()
        self.confidence = self.data.get('confidence', 0.5)
        self.win_rate = self.data.get('win_rate', 0.5)
        self.total_trades = self.data.get('total_trades', 0)
        self.winning_trades = self.data.get('winning_trades', 0)
        self.avg_profit = self.data.get('avg_profit', 0.0)
        self.monthly_stats = self.data.get('monthly_stats', {})
        self.client_stats = self.data.get('client_stats', {})

        LOG.info(f"Global AI loaded: Confidence={self.confidence:.3f}, WinRate={self.win_rate:.3f}")

    def _load_data(self) -> Dict:
        """Load AI data from file"""
        default = {
            'confidence': 0.5,
            'win_rate': 0.5,
            'total_trades': 0,
            'winning_trades': 0,
            'avg_profit': 0.0,
            'monthly_stats': {},
            'client_stats': {},
            'trade_history': [],
            'last_updated': None,
            'created_at': self._now_ist().isoformat()
        }

        if os.path.exists(self.ai_file):
            try:
                with open(self.ai_file, 'r') as f:
                    loaded = json.load(f)
                    default.update(loaded)
            except Exception as e:
                LOG.error(f"Failed to load AI data: {e}")

        return default

    def _now_ist(self):
        """Get current IST time"""
        from datetime import datetime, timezone, timedelta
        ist = timezone(timedelta(hours=5, minutes=30))
        return datetime.now(ist)

    def save_data(self):
        """Save AI data to file"""
        with self.lock:
            self.data.update({
                'confidence': self.confidence,
                'win_rate': self.win_rate,
                'total_trades': self.total_trades,
                'winning_trades': self.winning_trades,
                'avg_profit': self.avg_profit,
                'monthly_stats': self.monthly_stats,
                'client_stats': self.client_stats,
                'last_updated': self._now_ist().isoformat()
            })
            try:
                with open(self.ai_file, 'w') as f:
                    json.dump(self.data, f, indent=4, default=str)
            except Exception as e:
                LOG.error(f"Failed to save AI data: {e}")

    def update_from_trade(self, client_id: str, pnl: float, trade_data: Dict = None):
        """Update AI with trade result"""
        with self.lock:
            self.total_trades += 1
            if pnl > 0:
                self.winning_trades += 1

            if self.total_trades > 0:
                self.win_rate = self.winning_trades / self.total_trades

            if self.total_trades == 1:
                self.avg_profit = pnl
            else:
                self.avg_profit = (self.avg_profit * (self.total_trades - 1) + pnl) / self.total_trades

            base_confidence = 0.5
            win_rate_contrib = (self.win_rate - 0.5) * 0.3
            profit_contrib = min(0.2, self.avg_profit / 50000)
            self.confidence = max(0.1, min(0.9, base_confidence + win_rate_contrib + profit_contrib))

            if client_id not in self.client_stats:
                self.client_stats[client_id] = {
                    'trades': 0,
                    'profit': 0.0,
                    'winning_trades': 0,
                    'best_trade': 0.0,
                    'worst_trade': 0.0
                }

            client_stat = self.client_stats[client_id]
            client_stat['trades'] += 1
            client_stat['profit'] += pnl
            if pnl > 0:
                client_stat['winning_trades'] += 1
            if pnl > client_stat['best_trade']:
                client_stat['best_trade'] = pnl
            if pnl < client_stat['worst_trade']:
                client_stat['worst_trade'] = pnl

            month = self._now_ist().strftime("%Y-%m")
            if month not in self.monthly_stats:
                self.monthly_stats[month] = {'trades': 0, 'profit': 0.0, 'winning_trades': 0}

            month_stat = self.monthly_stats[month]
            month_stat['trades'] += 1
            month_stat['profit'] += pnl
            if pnl > 0:
                month_stat['winning_trades'] += 1

            if trade_data:
                trade_record = {
                    'client_id': client_id,
                    'timestamp': self._now_ist().isoformat(),
                    'pnl': pnl,
                    'confidence': self.confidence,
                    'entry_data': trade_data.get('entry_data', {}),
                    'exit_reason': trade_data.get('exit_reason', '')
                }
                self.data.setdefault('trade_history', []).append(trade_record)
                if len(self.data['trade_history']) > 1000:
                    self.data['trade_history'] = self.data['trade_history'][-1000:]

            self.save_data()

    def calculate_market_sentiment(self, real_vix: float) -> float:
        """Calculate current market sentiment score"""
        if not real_vix:
            return 0.5
        if real_vix < 12:
            return 0.8
        elif real_vix < 18:
            return 0.5
        elif real_vix < 25:
            return 0.3
        else:
            return 0.1

    def allow_entry(self, atm_premium_pct: float, prev_premium_pct: float, noise: float, real_vix: float = None, expiry_str: str = None) -> bool:
        """AI decision for entry - TEMPORARY BYPASS VERSION"""

        # =====================================================
        # TEMPORARY FIX: FIRST 50 TRADES - ALLOW EVERYTHING
        # =====================================================
        if self.total_trades < 50:
            print(f"✅ AI LEARNING PHASE: Trade {self.total_trades+1}/50 - Allowing entry")
            return True  # Sab kuch allow karo
        # =====================================================

        # 1. PREMIUM SPIKE CHECK
        spike_threshold = 1.15
        if expiry_str:
            expiry_month = expiry_str[2:5]
            far_expiry_months = ["FEB", "MAR", "APR", "MAY", "JUN"]
            if expiry_month in far_expiry_months:
                spike_threshold = 1.30

        if prev_premium_pct > 0 and atm_premium_pct > prev_premium_pct * spike_threshold:
            print(f"❌ AI: Premium spike {prev_premium_pct:.1f}% → {atm_premium_pct:.1f}%")
            return False

        # 2. EXPIRY PREMIUM CHECK
        if expiry_str and real_vix:
            expiry_month = expiry_str[2:5]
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
                    print(f"❌ AI: Premium {atm_premium_pct:.1f}% too high for {expiry_month} (max: {expected_max:.1f}%)")
                    return False

        # 3. NOISE CHECK
        noise_threshold = 0.0008
        if real_vix:
            if real_vix > 25:
                noise_threshold = 0.0006
            elif real_vix < 12:
                noise_threshold = 0.0012

        # FIXED MULTIPLIER FOR NOW
        multiplier = 1.0  # Instead of (0.70 + 0.40 * self.confidence + 0.30 * self.win_rate)
        dynamic_threshold = noise_threshold * multiplier
        if noise > dynamic_threshold:
            print(f"❌ AI: Noise {noise*10000:.0f}bps too high")
            return False

        # 4. CONFIDENCE CHECK - COMMENTED
        # if self.confidence < 0.3:
        #     print(f"❌ AI: Confidence {self.confidence:.2f} too low")
        #     return False

        # 5. RECENT PERFORMANCE - SMART CHECK
        if self.total_trades < 5:
            print(f"✅ AI STARTUP: Only {self.total_trades} trades, allowing entry")
        else:
            lookback_trades = min(20, self.total_trades)
            recent_history = self.data.get('trade_history', [])[-lookback_trades:]
            actual_recent_trades = len(recent_history)

            if actual_recent_trades >= 3:
                recent_wins = sum(1 for t in recent_history if t.get('pnl', 0) > 0)

                if recent_wins == 0:
                    print(f"⚠️ AI: Recent 0 wins but allowing (learning phase)")
                    # Allow entry even with 0 recent wins
                else:
                    recent_win_rate = recent_wins / actual_recent_trades
                    threshold = max(0.15, self.win_rate * 0.4)  # Lower threshold
                    if recent_win_rate < threshold:
                        print(f"⚠️ AI: Recent win rate {recent_win_rate:.1%} low but allowing")
                        # Allow entry even with low recent win rate
            else:
                print(f"✅ AI: Only {actual_recent_trades} recent trades, allowing entry")

        # 6. FAR EXPIRY PREMIUM
        if expiry_str and expiry_str[2:5] in ["FEB", "MAR"]:
            if atm_premium_pct < 2.5:
                print(f"❌ AI: Far expiry premium {atm_premium_pct:.1f}% too low")
                return False

        # 7. MARKET SENTIMENT FINAL CHECK
        if real_vix:
            market_sentiment = self.calculate_market_sentiment(real_vix)
            if market_sentiment < 0.2 and self.confidence < 0.5:
                # Don't reject, just warn
                print(f"⚠️ AI: Market sentiment low ({market_sentiment:.2f}) but allowing")

        print(f"✅ AI: All checks passed, allowing entry")
        return True

    def get_summary(self) -> Dict:
        """Get AI summary"""
        recent_trades_to_check = min(50, self.total_trades)
        recent_history = self.data.get('trade_history', [])[-recent_trades_to_check:]
        actual_recent_trades = len(recent_history)

        if actual_recent_trades > 0:
            recent_pnl = sum(t.get('pnl', 0) for t in recent_history)
            recent_wins = sum(1 for t in recent_history if t.get('pnl', 0) > 0)
            recent_win_rate = recent_wins / actual_recent_trades
            recent_avg_pnl = recent_pnl / actual_recent_trades
        else:
            recent_win_rate = 0.0
            recent_avg_pnl = 0.0

        return {
            'confidence': round(self.confidence, 3),
            'win_rate': round(self.win_rate, 3),
            'recent_win_rate': round(recent_win_rate, 3),
            'avg_profit': round(self.avg_profit, 0),
            'recent_avg_pnl': round(recent_avg_pnl, 0),
            'total_trades': self.total_trades,
            'recent_trades_analyzed': actual_recent_trades,
            'month': self._now_ist().strftime("%B %Y"),
            'last_updated': self.data.get('last_updated'),
            'active_clients': len(self.client_stats)
        }
# ====================== MARKET DATA HUB ======================
class MarketDataHub:
    """Centralized market data provider"""

    def __init__(self, api):
        self.api = api
        self.nifty_ltp = 0.0
        self.vix_value = 13.5
        self.last_update = 0
        self.lock = RLock()

        # Caching
        self.ltp_cache = {}
        self.ltp_cache_time = {}
        self.vix_cache_file = "vix_cache.json"
        self.vix_cache_time = 0
        self.vix_cache_duration = 120  # 2 minutes

        # YEH DO LINES ADD KARO ↓↓↓
        self.expiry_cache = {}
        self.expiry_cache_time = {}
        # YEH DO LINES ADD KARO ↑↑↑

        LOG.info("Market Data Hub initialized")

    def update_all(self):
        """Update all market data"""
        with self.lock:
            current_time = time.time()

            # Update NIFTY LTP every 3 seconds
            if current_time - self.last_update >= 3:
                try:
                    self.nifty_ltp = self._get_nifty_future_ltp()
                    self.vix_value = self._get_real_vix()
                    self.last_update = current_time

                    # Clean old cache
                    self._clean_cache()  # ← YEH PEHLE SE HAI

                    # YEH NAYI LINE ADD KARO ↓↓↓
                    #self.clear_expiry_cache()  # FUT cache clear karo
                    # YEH NAYI LINE ADD KARO ↑↑↑

                except Exception as e:
                    LOG.error(f"Market data update error: {e}")

    def _get_nifty_future_ltp(self) -> float:
        """Get NIFTY future LTP - EXACT SINGLE BOT LOGIC"""
        try:
            # Try multiple search terms
            search_terms = ["NIFTY", "NIFTYFUT", "NIFTY25", "NIFTY26"]

            for term in search_terms:
                try:
                    res = self.api.searchscrip(exchange="NFO", searchtext=term)
                    if res and res.get('values'):
                        for item in res['values']:
                            tsym = item.get('tsym', '')
                            if (tsym.endswith('F') and 'W' not in tsym
                                    and 'NIFTY' in tsym and len(tsym) > 8):

                                token = item['token']
                                q = self.api.get_quotes(exchange="NFO",
                                                        token=token)
                                ltp = float(q.get('lp') or q.get('ltp') or 0)

                                if 15000 < ltp < 40000:
                                    LOG.debug(
                                        f"NIFTY FUT found: {tsym} @ {ltp}")
                                    return ltp
                except:
                    continue

            # Fallback to NIFTY index
            try:
                idx = self.api.get_quotes(exchange="NSE", token="26000")
                ltp = float(idx.get('lp') or idx.get('ltp') or 0)
                if ltp > 15000:
                    LOG.debug(f"Using NIFTY index: {ltp}")
                    return ltp
            except:
                pass

        except Exception as e:
            LOG.error(f"Error fetching NIFTY: {e}")

        # Return cached value
        return self.nifty_ltp if self.nifty_ltp > 0 else 25800.0

    def get_nifty_future_ltp_for_expiry(self, expiry_date: date) -> float:
        """
        Get NIFTY future LTP for SPECIFIC expiry (same as options expiry)
        SIMPLE FIX - Use exact symbol format that we know works
        """
        # Format expiry for search - EXACT format from test
        expiry_str = expiry_date.strftime("%d%b%y").upper()  # "27JAN26"
        # Method 1: Try exact symbol that we know works
        exact_symbol = f"NIFTY{expiry_str}F"  # NIFTY27JAN26F
        LOG.info(f"🔍 Trying exact future symbol: {exact_symbol}")
        ltp = self.get_ltp(exact_symbol)
        if ltp > 15000 and ltp < 40000:
            LOG.info(f"✅ EXACT FUTURE FOUND → {exact_symbol} @ {ltp}")
            return ltp
        # Method 2: Try alternative formats
        alternative_symbols = [
            f"NIFTY{expiry_date.strftime('%b%y').upper()}FUT",  # NIFTYJAN26FUT
            f"NIFTY{expiry_date.strftime('%b').upper()}FUT",  # NIFTYJANFUT
            f"NIFTY{expiry_date.strftime('%b%y').upper()}",  # NIFTYJAN26
            f"NIFTY{expiry_date.strftime('%b').upper()}",  # NIFTYJAN
        ]
        for symbol in alternative_symbols:
            LOG.debug(f" Trying alternative: {symbol}")
            ltp = self.get_ltp(symbol)
            if ltp > 15000:
                LOG.info(f"✅ FUTURE FOUND → {symbol} @ {ltp}")
                return ltp
        # Method 3: Search via API (fallback)
        LOG.info(
            f"🔍 Searching via API for {expiry_date.strftime('%b%y')} future")
        try:
            search_terms = [
                f"NIFTY{expiry_date.strftime('%b%y').upper()}",
                f"NIFTY{expiry_date.strftime('%b').upper()}FUT",
                f"NIFTY {expiry_date.strftime('%b').upper()} FUT",
            ]
            for term in search_terms:
                LOG.debug(f" Searching: '{term}'")
                res = self.api.searchscrip(exchange="NFO", searchtext=term)
                if res and res.get("values"):
                    for item in res["values"]:
                        tsym = item.get("tsym", "")
                        if ("FUT" in tsym.upper()
                                or tsym.endswith("F")) and "NIFTY" in tsym:
                            ltp = self.get_ltp(tsym)
                            if ltp > 15000:
                                LOG.info(
                                    f"✅ FUTURE FOUND via search → {tsym} @ {ltp}"
                                )
                                return ltp
        except Exception as e:
            LOG.error(f"Search error: {e}")
        # Final fallback: Use current month future
        LOG.warning(
            f"⚠️ No future found for {expiry_date}, using current month")
        current_fut = self.nifty_ltp
        if current_fut <= 0:
            current_fut = self._get_nifty_future_ltp()
        return current_fut if current_fut > 15000 else 25800.0

    def _get_real_vix(self) -> float:
        """Get real India VIX with caching"""
        current_time = time.time()

        # Check cache first
        if (current_time - self.vix_cache_time) < self.vix_cache_duration:
            if os.path.exists(self.vix_cache_file):
                try:
                    with open(self.vix_cache_file, 'r') as f:
                        data = json.load(f)
                        if current_time - data.get(
                                'timestamp', 0) < self.vix_cache_duration:
                            cached_vix = data.get('vix', 13.5)
                            if 8 <= cached_vix <= 60:
                                return cached_vix
                except:
                    pass

        try:
            # Check if it's Sunday
            if now_ist().weekday() == 6:
                LOG.debug("Sunday - using cached VIX")
                return self.vix_value

            url = "https://www.nseindia.com/api/equity-stockIndices?index=INDIA%20VIX"
            headers = {
                "User-Agent":
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Accept": "application/json, text/plain, */*",
                "Accept-Language": "en-US,en;q=0.9",
                "Referer":
                "https://www.nseindia.com/market-data/volatility-index",
                "Origin": "https://www.nseindia.com",
                "Connection": "keep-alive"
            }

            session = requests.Session()
            session.headers.update(headers)

            # Initial request to get cookies
            session.get("https://www.nseindia.com", timeout=5)
            time.sleep(1)

            # Fetch VIX data
            response = session.get(url, timeout=10)

            if response.status_code == 200:
                data = response.json()
                if 'data' in data and len(data['data']) > 0:
                    vix_data = data['data'][0]
                    vix_value = float(vix_data.get('lastPrice', 0))

                    # Validate VIX value
                    if 8 <= vix_value <= 60:
                        # Save to cache
                        cache_data = {
                            'timestamp': current_time,
                            'vix_value': vix_value
                        }

                        with open(self.vix_cache_file, 'w') as f:
                            json.dump(cache_data, f, indent=4)

                        self.vix_cache_time = current_time
                        LOG.info(f"Real VIX fetched: {vix_value:.2f}")
                        return vix_value
                    else:
                        LOG.warning(f"Invalid VIX value: {vix_value}")

            LOG.warning(f"VIX fetch failed: HTTP {response.status_code}")

        except requests.exceptions.RequestException as e:
            LOG.error(f"VIX network error: {e}")
        except Exception as e:
            LOG.error(f"VIX fetch error: {e}")

        # Return cached value
        return self.vix_value

    def get_ltp(self, symbol: str) -> float:
        """Get LTP for a symbol - FIXED VERSION"""
        current_time = time.time()

        # Check cache first
        if symbol in self.ltp_cache:
            cache_time = self.ltp_cache_time.get(symbol, 0)
            if current_time - cache_time < 5:  # 5 second cache
                cached_value = self.ltp_cache[symbol]
                LOG.debug(f"Using cached LTP for {symbol}: {cached_value}")
                return cached_value

        LOG.debug(f"Fetching fresh LTP for: {symbol}")

        retries = 3
        for attempt in range(retries):
            try:
                # Search for the symbol
                search_result = self.api.searchscrip(exchange="NFO",
                                                     searchtext=symbol)

                if not search_result or not search_result.get('values'):
                    LOG.debug(f"No results found for {symbol}")
                    time.sleep(1)
                    continue

                # Get token from first result
                token = search_result['values'][0]['token']
                found_symbol = search_result['values'][0].get('tsym', symbol)
                LOG.debug(f"Found: {found_symbol} (Token: {token})")

                # Get quote
                quote_result = self.api.get_quotes(exchange="NFO", token=token)

                if not quote_result:
                    LOG.debug(f"No quote returned for {symbol}")
                    time.sleep(1)
                    continue

                # Try to extract LTP from various possible fields
                ltp = 0.0

                # Common LTP field names in Shoonya API
                ltp_fields = [
                    'lp', 'ltp', 'LTP', 'last_price', 'lastprice', 'lastPrice'
                ]

                for field in ltp_fields:
                    if field in quote_result:
                        try:
                            field_value = quote_result[field]
                            if field_value:
                                ltp = float(field_value)
                                if ltp > 0:
                                    break
                        except (ValueError, TypeError):
                            continue

                if ltp > 0:
                    LOG.debug(f"LTP for {symbol}: {ltp}")

                    # Cache the result
                    self.ltp_cache[symbol] = ltp
                    self.ltp_cache_time[symbol] = current_time

                    # Also cache by found symbol if different
                    if found_symbol != symbol:
                        self.ltp_cache[found_symbol] = ltp
                        self.ltp_cache_time[found_symbol] = current_time

                    return ltp
                else:
                    LOG.debug(f"Zero/Invalid LTP for {symbol}")
                    time.sleep(1)

            except Exception as e:
                LOG.debug(
                    f"Error fetching {symbol} (attempt {attempt+1}/{retries}): {e}"
                )
                time.sleep(1)

        # If all retries fail, return 0
        LOG.debug(f"Failed to fetch LTP for {symbol} after {retries} attempts")
        return 0.0

    def get_option_chain(self, expiry_str: str, strikes: List[int]) -> Dict:
        """Get option chain data for specific strikes"""
        chain_data = {}

        for strike in strikes:
            for opt_type in ['C', 'P']:
                symbol = f"NIFTY{expiry_str}{opt_type}{strike}"
                ltp = self.get_ltp(symbol)

                if ltp > 0:
                    chain_data[f"{strike}{opt_type}"] = {
                        'symbol': symbol,
                        'ltp': ltp,
                        'strike': strike,
                        'type': 'CE' if opt_type == 'C' else 'PE'
                    }

        return chain_data

    def _clean_cache(self):
        """कैश साफ करने का तरीका बदलें"""
        current_time = time.time()
        to_delete = []

        for symbol, cache_time in list(self.ltp_cache_time.items()):
            if current_time - cache_time > 10:  # 30 की जगह 10 सेकंड
                to_delete.append(symbol)

        # FUTURE के लिए अलग ट्रीटमेंट
        future_symbols = [
            k for k in self.ltp_cache.keys() if 'FUT' in k or 'NIFTY' in k
        ]
        for sym in future_symbols:
            if sym in self.ltp_cache_time:
                if current_time - self.ltp_cache_time[
                        sym] > 5:  # FUTURE सिर्फ 5 सेकंड
                    to_delete.append(sym)

        for symbol in to_delete:
            self.ltp_cache.pop(symbol, None)
            self.ltp_cache_time.pop(symbol, None)

        # विशेष रूप से NIFTY FUTURE कैश साफ करें
        nifty_keys = [
            k for k in self.ltp_cache.keys()
            if 'NIFTY' in k and ('FUT' in k or k.endswith('F'))
        ]
        for key in nifty_keys:
            if key in self.ltp_cache_time and current_time - self.ltp_cache_time[
                    key] > 3:
                self.ltp_cache.pop(key, None)
                self.ltp_cache_time.pop(key, None)

    def clear_expiry_cache(self, expiry_date: date = None):
        """Clear cache for specific expiry - FUTURE SYMBOLS KE LIYE"""
        try:
            if expiry_date:
                # Specific expiry clear karo
                expiry_str = expiry_date.strftime("%d%b%y").upper()

                # FUT wale symbols dhoondho
                keys_to_delete = []
                for key in self.ltp_cache.keys():
                    if 'FUT' in key and expiry_str in key:
                        keys_to_delete.append(key)

                # Delete karo
                for key in keys_to_delete:
                    self.ltp_cache.pop(key, None)
                    self.ltp_cache_time.pop(key, None)

                LOG.debug(
                    f"Cleared {len(keys_to_delete)} symbols for {expiry_str}")

            else:
                # Saare FUT symbols clear karo
                keys_to_delete = [
                    k for k in self.ltp_cache.keys() if 'FUT' in k
                ]

                for key in keys_to_delete:
                    self.ltp_cache.pop(key, None)
                    self.ltp_cache_time.pop(key, None)

                LOG.debug(f"Cleared all FUT symbols: {len(keys_to_delete)}")

        except Exception as e:
            LOG.error(f"Cache clear error: {e}")


# ====================== EXPIRY CALCULATION FUNCTIONS ======================
def get_target_expiry() -> date:
    """Expiry date nikale - Single Bot wala logic"""
    today = now_ist().date()

    # Last Tuesday kaise nikale
    def last_tuesday(year: int, month: int) -> date:
        """Mahine ka last Tuesday"""
        if month == 12:
            next_month_start = date(year + 1, 1, 1)
        else:
            next_month_start = date(year, month + 1, 1)

        last_day = next_month_start - timedelta(days=1)

        # Tuesday dhundho (Tuesday = 1)
        while last_day.weekday() != 1:
            last_day -= timedelta(days=1)

        return last_day

    # Current month ki expiry
    this_month_expiry = last_tuesday(today.year, today.month)
    days_left = (this_month_expiry - today).days

    # Agar 7 din se kam bache hain to next month ki expiry use karo
    if days_left <= 7:
        next_month = today.month + 1 if today.month < 12 else 1
        next_year = today.year + (1 if today.month == 12 else 0)
        return last_tuesday(next_year, next_month)

    return this_month_expiry


def build_expiry_str(expiry_date: date) -> str:
    """Date ko '27JAN26' format mein convert kare"""
    return expiry_date.strftime("%d%b%y").upper()


# ====================== END EXPIRY FUNCTIONS ======================


# ====================== TRADING CLIENT ======================
class TradingClient:
    """Individual trading client with complete FINSUTRA v4.0 logic"""

    def __init__(self, client_id: str, config_path: Path,
                 market_data: MarketDataHub, global_ai: GlobalAIManager):
        self.client_id = client_id
        self.config_path = config_path
        self.market_data = market_data
        self.global_ai = global_ai

        # Load configuration and state
        self.config = self._load_config()
        self.state = self._load_state()

        # Client details
        self.name = self.config.get("name", f"Client_{client_id}")
        self.email = self.config.get("email", "")
        self.units = max(1, int(self.config.get("units", 1)))
        self.bot_active = self.config.get("bot_active", False)
        self.paper_trade = self.config.get("paper_trade", True)
        self.trade_mode = self.config.get("trade_mode", "virtual")

        # Trading parameters (EXACT SINGLE BOT VALUES)
        self.lot_size = 65  # FIXED 65
        self.buy_qty = self.lot_size * self.units
        self.sell_qty = 2 * self.lot_size * self.units
        self.margin_per_lot = 300000
        self.risk_percent = 3.0
        self.max_loss_value = self.margin_per_lot * self.units * (
            self.risk_percent / 100.0)

        # Trading state
        self.iv_history = []
        self.noise_history = []
        self.last_price = 0.0
        self.stale_count = 0
        self.last_good_fut = 0.0
        self.last_good_time = time.time()
        self.feed_dead_alert_sent = False
        self.exit_orders_placed = False

        # Status tracking
        self.last_status_check = 0
        self.last_processing = 0
        self.consecutive_errors = 0
        self.last_error_time = 0

        # Lock for thread safety
        self.lock = Lock()

        LOG.info(
            f"Client loaded: {self.name} | Units: {self.units} | "
            f"Active: {self.bot_active} | Mode: {self.trade_mode.upper()}")

    def _load_config(self) -> Dict:
        """Load client configuration"""
        config_file = self.config_path / "config.json"
        default = {
            "client_id": self.client_id,
            "name": self.client_id,
            "email": "",
            "units": 1,
            "bot_active": False,
            "paper_trade": True,
            "trade_mode": "virtual",
            "created_at": now_ist().isoformat(),
            "updated_at": now_ist().isoformat()
        }

        if config_file.exists():
            try:
                with open(config_file, 'r') as f:
                    loaded = json.load(f)
                    default.update(loaded)
            except Exception as e:
                LOG.error(f"Config load error for {self.client_id}: {e}")

        return default

    def _load_state(self) -> Dict:
        """Load client trading state"""
        # Try MongoDB first
        state = mongo_manager.load_client_state(self.client_id)

        if not state:
            # Fallback to JSON
            state_file = self.config_path / "state.json"
            if state_file.exists():
                try:
                    with open(state_file, 'r') as f:
                        state = json.load(f)
                except:
                    pass

        # Default state
        default = {
            "position_open": False,
            "entry_time": None,
            "entry_nifty": 0.0,
            "buy_ce_strike": None,
            "buy_pe_strike": None,
            "short_ce_strike": None,
            "short_pe_strike": None,
            "buy_ce_premium": 0.0,
            "buy_pe_premium": 0.0,
            "sell_ce_premium": 0.0,
            "sell_pe_premium": 0.0,
            "entry_combined_premium": 0.0,
            "current_mtm": 0.0,
            "realized_pnl": 0.0,
            "total_trades": 0,
            "winning_trades": 0,
            "current_expiry": None,
            "entry_lock_until": None,
            "exit_pending": False,
            "real_vix_at_entry": 0.0,
            "ai_confidence_at_entry": 0.0,
            "last_action": None,
            "last_action_time": None,
            "updated_at": now_ist().isoformat()
        }

        default.update(state)
        return default

    def save_state(self):
        """Save client trading state"""
        with self.lock:
            self.state['updated_at'] = now_ist().isoformat()

            # Save to MongoDB
            mongo_manager.save_client_state(self.client_id, self.state)

            # Also save to JSON for backup
            try:
                state_file = self.config_path / "state.json"
                with open(state_file, 'w') as f:
                    json.dump(self.state, f, indent=4, default=str)
            except Exception as e:
                LOG.error(f"JSON state save failed for {self.client_id}: {e}")

    def save_config(self):
        """Save client configuration"""
        with self.lock:
            self.config['updated_at'] = now_ist().isoformat()

            try:
                config_file = self.config_path / "config.json"
                with open(config_file, 'w') as f:
                    json.dump(self.config, f, indent=4, default=str)
            except Exception as e:
                LOG.error(f"Config save failed for {self.client_id}: {e}")

    def check_bot_status(self):
        """Check if bot status changed"""
        current_time = time.time()
        if current_time - self.last_status_check < 10:  # Check every 10 seconds
            return

        try:
            config_file = self.config_path / "config.json"
            if config_file.exists():
                with open(config_file, 'r') as f:
                    new_config = json.load(f)

                old_active = self.bot_active
                new_active = new_config.get("bot_active", False)

                if old_active != new_active:
                    LOG.info(
                        f"{self.name}: Bot status changed {old_active} → {new_active}"
                    )
                    self.bot_active = new_active
                    self.config["bot_active"] = new_active

                    # Notify admin
                    if new_active:
                        email_manager.send_admin_alert(
                            self.name, "BOT ACTIVATED",
                            f"Client bot has been activated.\nUnits: {self.units}\nMode: {self.trade_mode}"
                        )
                    else:
                        email_manager.send_admin_alert(
                            self.name, "BOT PAUSED",
                            "Client bot has been paused.\nOpen positions will be monitored."
                        )

                # Update other config values
                old_units = self.units
                self.config.update(new_config)
                self.units = max(1, int(self.config.get("units", 1)))
                self.paper_trade = self.config.get("paper_trade", True)
                self.trade_mode = self.config.get("trade_mode", "virtual")

                # Recalculate quantities if units changed
                if old_units != self.units:
                    self.buy_qty = self.lot_size * self.units
                    self.sell_qty = 2 * self.lot_size * self.units
                    self.max_loss_value = self.margin_per_lot * self.units * (
                        self.risk_percent / 100.0)

                    LOG.info(
                        f"{self.name}: Units updated {old_units} → {self.units}"
                    )

        except Exception as e:
            LOG.error(f"Status check error for {self.client_id}: {e}")

        self.last_status_check = current_time

    def place_order(self, side: str, qty: int, strike: int, opt_type: str,
                    expiry_str: str) -> Dict:
        """Place order with real status verification"""
        symbol = f"NIFTY{expiry_str}{'C' if opt_type in ['C', 'CE'] else 'P'}{strike}"

        LOG.info(f"{self.name}: {side} {qty}x {symbol}")

        # Paper trading
        if self.paper_trade or self.trade_mode == "virtual":
            price = self.market_data.get_ltp(symbol) or (100 if 'C' in opt_type
                                                         else 80)
            time.sleep(0.1)

            order_result = {
                "status": "COMPLETE",
                "avg_price": price,
                "order_id": f"PAPER_{int(time.time())}",
                "symbol": symbol,
                "quantity": qty,
                "side": side
            }

            LOG.debug(f"{self.name}: Paper order executed @ {price:.2f}")
            return order_result

        # Real trading
        try:
            # Place order
            res = self.market_data.api.place_order(
                buy_or_sell=side,
                product_type='M',
                exchange='NFO',
                tradingsymbol=symbol,
                quantity=qty,
                discloseqty=0,
                price_type='MKT',
                price=0,
                trigger_price=0,
                retention='DAY',
                remarks=f'FINSUTRA_{self.client_id}')

            order_id = res.get('norenordno', 'UNKNOWN')
            LOG.debug(f"{self.name}: Order placed, ID: {order_id}")

            # Verify order status with retries
            for attempt in range(5):
                time.sleep(2)  # Wait for execution

                try:
                    orders = self.market_data.api.get_order_book()
                    for o in orders:
                        if (o.get("norenordno") == order_id
                                or (o.get("tradingsymbol") == symbol
                                    and o.get("remarks")
                                    == f'FINSUTRA_{self.client_id}')):

                            status = str(o.get("status", "")).upper()
                            avg_price = float(
                                o.get("avgprc") or o.get("avg_price") or 0)

                            if status in ("COMPLETE", "TRADED", "FILLED"):
                                if avg_price <= 0:
                                    avg_price = self.market_data.get_ltp(
                                        symbol)

                                LOG.info(
                                    f"{self.name}: Order {order_id} executed @ {avg_price:.2f}"
                                )

                                return {
                                    "status": "COMPLETE",
                                    "avg_price": avg_price,
                                    "order_id": order_id,
                                    "symbol": symbol,
                                    "quantity": qty,
                                    "side": side,
                                    "broker_status": status
                                }

                            elif status in ("REJECTED", "CANCELLED", "REJ"):
                                reason = o.get("rejreason", "Unknown reason")
                                LOG.warning(
                                    f"{self.name}: Order {order_id} rejected: {reason}"
                                )

                                return {
                                    "status": "REJECTED",
                                    "reason": reason,
                                    "order_id": order_id,
                                    "symbol": symbol
                                }

                            elif status in ("OPEN", "PENDING"):
                                if attempt == 4:  # Last attempt
                                    LOG.warning(
                                        f"{self.name}: Order {order_id} still pending"
                                    )

                                    # Cancel pending order
                                    try:
                                        self.market_data.api.cancel_order(
                                            orderno=order_id,
                                            remarks=
                                            "Auto-cancel: Pending too long")
                                    except:
                                        pass

                                    return {
                                        "status": "REJECTED",
                                        "reason": "Order pending timeout",
                                        "order_id": order_id
                                    }
                                continue

                except Exception as e:
                    LOG.error(
                        f"{self.name}: Order book check error (attempt {attempt+1}): {e}"
                    )
                    time.sleep(1)

            # If we get here, order verification failed
            LOG.error(f"{self.name}: Order verification failed for {symbol}")
            return {
                "status": "UNKNOWN",
                "reason": "Verification failed",
                "order_id": order_id
            }

        except Exception as e:
            LOG.error(f"{self.name}: Order placement error for {symbol}: {e}")
            return {"status": "REJECTED", "reason": str(e), "symbol": symbol}

    def calculate_mtm(self) -> float:
        """Calculate current MTM - EXACT SINGLE BOT LOGIC"""
        if not self.state["position_open"]:
            return 0.0

        e = self.state.get("current_expiry")
        if not e:
            return 0.0

        try:
            # Entry premiums
            entry_ce_buy = float(self.state.get("buy_ce_premium", 0))
            entry_pe_buy = float(self.state.get("buy_pe_premium", 0))
            entry_ce_sell = float(self.state.get("sell_ce_premium", 0))
            entry_pe_sell = float(self.state.get("sell_pe_premium", 0))

            # Current premiums
            curr_ce_buy = self.market_data.get_ltp(
                f"NIFTY{e}C{self.state['buy_ce_strike']}") or entry_ce_buy
            curr_pe_buy = self.market_data.get_ltp(
                f"NIFTY{e}P{self.state['buy_pe_strike']}") or entry_pe_buy
            curr_ce_sell = self.market_data.get_ltp(
                f"NIFTY{e}C{self.state['short_ce_strike']}") or entry_ce_sell
            curr_pe_sell = self.market_data.get_ltp(
                f"NIFTY{e}P{self.state['short_pe_strike']}") or entry_pe_sell

            # P&L calculation (EXACT SINGLE BOT FORMULA)
            pnl_ce_buy = (curr_ce_buy - entry_ce_buy) * self.buy_qty
            pnl_pe_buy = (curr_pe_buy - entry_pe_buy) * self.buy_qty
            pnl_ce_sell = (entry_ce_sell - curr_ce_sell) * self.sell_qty
            pnl_pe_sell = (entry_pe_sell - curr_pe_sell) * self.sell_qty

            mtm = pnl_ce_buy + pnl_pe_buy + pnl_ce_sell + pnl_pe_sell

            # Update state
            self.state["current_mtm"] = round(mtm)
            self.save_state()

            return mtm

        except Exception as e:
            LOG.error(f"{self.name}: MTM calculation error: {e}")
            return 0.0

    def check_exit_conditions(self, current_price: float) -> Optional[str]:
        """Check exit conditions - EXACT SINGLE BOT LOGIC"""
        if not self.state["position_open"]:
            return None

        # 1. 15-Point Breach
        short_ce = self.state.get("short_ce_strike", 0)
        short_pe = self.state.get("short_pe_strike", 0)

        if current_price >= short_ce - 15 or current_price <= short_pe + 15:
            return "15-Point Breach"

        # 2. Premium Decay
        buy_ce_prem = self.state.get("buy_ce_premium", 0)
        buy_pe_prem = self.state.get("buy_pe_premium", 0)
        combined = buy_ce_prem + buy_pe_prem

        if combined < 150:
            return "Premium Decay"

        # 3. Max Loss
        current_mtm = self.calculate_mtm()
        if current_mtm <= -self.max_loss_value:
            return f"Max Loss (₹{-self.max_loss_value:,.0f})"

        # 4. Expiry day exit (3:20 PM)
        expiry_date = None
        try:
            expiry_str = self.state.get("current_expiry", "")
            if expiry_str:
                expiry_date = datetime.strptime(expiry_str, "%d%b%y").date()
        except:
            pass

        if expiry_date and now_ist().date() == expiry_date:
            if now_ist().time() >= datetime.strptime('15:20', '%H:%M').time():
                return "Expiry Day Exit"

        # 5. Manual exit flag
        if self.state.get("manual_exit", False):
            return "Manual Exit"

        return None

    def exit_position(self, reason: str):
        """Exit position with proper order management"""
        if self.exit_orders_placed:
            LOG.warning(f"{self.name}: Exit already in progress")
            return

        self.exit_orders_placed = True
        LOG.info(f"{self.name}: EXIT INITIATED - {reason}")

        try:
            # Calculate MTM before exit
            exit_mtm = self.calculate_mtm()

            # Place exit orders if position is open
            e = self.state.get("current_expiry")
            if e and self.state["position_open"]:
                orders = []

                # Exit buy positions (sell)
                if self.state.get("buy_ce_strike"):
                    orders.append(
                        self.place_order('S', self.buy_qty,
                                         self.state["buy_ce_strike"], 'C', e))

                if self.state.get("buy_pe_strike"):
                    orders.append(
                        self.place_order('S', self.buy_qty,
                                         self.state["buy_pe_strike"], 'P', e))

                # Exit sell positions (buy back)
                if self.state.get("short_ce_strike"):
                    orders.append(
                        self.place_order('B', self.sell_qty,
                                         self.state["short_ce_strike"], 'C',
                                         e))

                if self.state.get("short_pe_strike"):
                    orders.append(
                        self.place_order('B', self.sell_qty,
                                         self.state["short_pe_strike"], 'P',
                                         e))

                # Check if any orders failed
                failed_orders = [
                    o for o in orders if o.get("status") != "COMPLETE"
                ]
                if failed_orders and not self.paper_trade:
                    LOG.error(
                        f"{self.name}: {len(failed_orders)} exit orders failed"
                    )

                    # Try to close remaining positions
                    for order in failed_orders:
                        if "symbol" in order:
                            LOG.warning(
                                f"{self.name}: Retrying failed order for {order['symbol']}"
                            )
                            # Implement retry logic here

            # Update trade record
            trade_data = {
                "client_id": self.client_id,
                "pnl": exit_mtm,
                "entry_time": self.state.get("entry_time"),
                "exit_time": now_ist().isoformat(),
                "exit_reason": reason,
                "entry_data": {
                    "nifty_price": self.state.get("entry_nifty", 0),
                    "vix": self.state.get("real_vix_at_entry", 0),
                    "ai_confidence": self.state.get("ai_confidence_at_entry",
                                                    0),
                    "strikes": {
                        "buy_ce": self.state.get("buy_ce_strike"),
                        "buy_pe": self.state.get("buy_pe_strike"),
                        "short_ce": self.state.get("short_ce_strike"),
                        "short_pe": self.state.get("short_pe_strike")
                    }
                }
            }

            # Save trade to database
            mongo_manager.save_trade(trade_data)

            # Update global AI
            self.global_ai.update_from_trade(self.client_id, exit_mtm,
                                             trade_data)

            # Update client statistics
            self.state["realized_pnl"] += exit_mtm
            self.state["total_trades"] += 1

            if exit_mtm > 0:
                self.state["winning_trades"] += 1

            # Reset position state
            self.state.update({
                "position_open": False,
                "exit_pending": False,
                "current_mtm": 0.0,
                "last_action": f"Exit: {reason}",
                "last_action_time": now_ist().isoformat(),
                "manual_exit": False,
                "bot_active": False   # ✅ VERY IMPORTANT
            })

            self.exit_orders_placed = False  # ✅ RESET LOCK
            self.save_state()
            # Send notifications
            win_rate = f"{self.state['winning_trades'] / self.state['total_trades']:.1%}" if self.state['total_trades'] > 0 else "0.0%"

            details = f"""
            • Exit Reason: {reason}
            • Trade P&L: ₹{exit_mtm:+,.0f}
            • Lifetime P&L: ₹{self.state['realized_pnl']:+,.0f}
            • Total Trades: {self.state['total_trades']}
            • Winning Trades: {self.state['winning_trades']}
            • Win Rate: {win_rate}
            """
            email_manager.send_admin_alert(self.name,
                                           f"EXIT - ₹{exit_mtm:+,.0f}",
                                           details)

            if self.email:
                email_manager.send_client_report(
                    self.name, self.email,
                    now_ist().strftime("%B %Y"), {
                        "total_pnl": exit_mtm,
                        "trades": 1,
                        "win_rate": 1.0 if exit_mtm > 0 else 0.0,
                        "avg_pnl": exit_mtm,
                        "best_trade": exit_mtm,
                        "worst_trade": exit_mtm,
                        "ai_confidence": self.global_ai.confidence,
                        "risk_percent": self.risk_percent
                    })

            LOG.info(f"{self.name}: EXIT COMPLETE - P&L ₹{exit_mtm:+,.0f}")

        except Exception as e:
            LOG.error(f"{self.name}: Exit error: {e}")
            import traceback
            traceback.print_exc()
        finally:
            self.exit_orders_placed = False

    def process(self):
        """Process client trading logic - UPDATED FOR BUDGET SUNDAY 2026"""
        # Check bot status
        self.check_bot_status()

        # Only process if bot is active
        if not self.bot_active:
            return

        # ✅ BUDGET SUNDAY 2026 OVERRIDE: 1 February 2026
        today = now_ist().date()
        if today == date(2026, 2, 1):
            LOG.info(f"✅ BUDGET SUNDAY 2026 OVERRIDE: Trading allowed on {today}")
            budget_sunday_override = True
        else:
            budget_sunday_override = False

        # Check market conditions (with budget Sunday override)
        if not budget_sunday_override and (not is_trading_day() or not is_market_open()):
            return

        # Throttle processing - 5 seconds between cycles
        current_time = time.time()
        if current_time - self.last_processing < 5:
            return
        self.last_processing = current_time

        try:
            # Update market data
            self.market_data.update_all()

            # ✅ BUDGET SUNDAY SPECIAL: On 1 Feb 2026, ensure we get fresh data
            if budget_sunday_override:
                # Extra market data refresh for budget Sunday
                for _ in range(3):  # Try 3 times
                    self.market_data.update_all()
                    if self.market_data.nifty_ltp > 15000:
                        break
                    time.sleep(1)

            fut = self.market_data.nifty_ltp

            # Validate FUT price
            if fut < 15000 or fut > 35000:
                self.stale_count += 1

                if self.stale_count >= 10 and not self.feed_dead_alert_sent:
                    email_manager.send_admin_alert(
                        self.name, "MARKET DATA STALE",
                        f"FUT price {fut} outside valid range for {self.stale_count} iterations\n"
                        f"Last good: {self.last_good_fut:.0f} @ {time.ctime(self.last_good_time)}"
                    )
                    self.feed_dead_alert_sent = True

                # Use last good price for position management
                if self.state["position_open"] and self.last_good_fut > 15000:
                    fut = self.last_good_fut
                else:
                    return
            else:
                # Reset stale count
                self.stale_count = 0
                self.feed_dead_alert_sent = False
                self.last_good_fut = fut
                self.last_good_time = current_time

            # Reset error counter on successful processing
            self.consecutive_errors = 0

            # If position open, check exit conditions
            if self.state["position_open"] and not self.state["exit_pending"]:
                exit_reason = self.check_exit_conditions(fut)
                if exit_reason:
                    self.exit_position(exit_reason)
                else:
                    # Update MTM
                    self.calculate_mtm()
                return

            # Check for new entry (only if no position)
            if not self.state["position_open"] and not self.state["exit_pending"]:
                self.check_and_enter(fut)

        except Exception as e:
            self.consecutive_errors += 1
            self.last_error_time = current_time

            LOG.error(f"{self.name}: Processing error: {e}")

            if self.consecutive_errors >= 5:
                email_manager.send_admin_alert(
                    self.name, "CLIENT ERROR THRESHOLD",
                    f"5 consecutive errors\nLast error: {e}\n"
                    f"Client may need manual intervention.")
                self.consecutive_errors = 0

    def check_and_enter(self, fut: float):
        """Check entry conditions and enter - FIXED FUTURE EXPIRY"""
        # Check entry lock
        lock_until = self.state.get("entry_lock_until")
        if lock_until:
            try:
                lock_time = datetime.fromisoformat(
                    lock_until.replace('Z', '+00:00'))
                if now_ist() < lock_time:
                    LOG.debug(
                        f"{self.name}: Entry locked until {lock_time.strftime('%H:%M:%S')}"
                    )
                    return
                else:
                    # Lock expired, remove it
                    self.state.pop("entry_lock_until", None)
                    self.save_state()
            except:
                self.state.pop("entry_lock_until", None)
                self.save_state()

        # Get expiry
        exp_date = get_target_expiry()
        expiry_str = build_expiry_str(exp_date)

        # ✅ FIX: Get future price for SAME expiry as options
        fut = self.market_data.get_nifty_future_ltp_for_expiry(exp_date)

        if fut < 15000 or fut > 35000:
            LOG.debug(f"{self.name}: Invalid FUT price: {fut}")
            return

        # 1. ATM XX50 check (using correct future price)
        atm = round(fut / 50) * 50
        if atm % 100 != 50:
            LOG.debug(f"{self.name}: ATM {atm} not XX50")
            return

        # 2. Max deviation check
        max_deviation = 15  # Strict mode
        if abs(fut - atm) > max_deviation:
            LOG.debug(f"{self.name}: FUT {fut} too far from ATM {atm}")
            return

        LOG.info(
            f"{self.name}: XX50 ENTRY CONFIRMED - ATM={atm}, FUT={fut:.0f}")

        # 3. Scan option chain (50 strike intervals)
        strikes = list(range(atm - 1000, atm + 1001, 50))
        ce_premiums = {}
        pe_premiums = {}

        LOG.debug(f"{self.name}: Scanning {len(strikes)} strikes...")
        for strike in strikes:
            ce_symbol = f"NIFTY{expiry_str}C{strike}"
            pe_symbol = f"NIFTY{expiry_str}P{strike}"

            ce_premiums[strike] = self.market_data.get_ltp(ce_symbol)
            pe_premiums[strike] = self.market_data.get_ltp(pe_symbol)

            # Small delay to avoid rate limiting
            time.sleep(0.05)

        # 4. Calculate ATM premium and IV%
        atm_ce = ce_premiums.get(atm, 0)
        atm_pe = pe_premiums.get(atm, 0)
        atm_premium_sum = atm_ce + atm_pe

        if atm_premium_sum == 0:
            LOG.warning(f"{self.name}: ATM premiums zero")
            return

        atm_premium_pct = round(atm_premium_sum * 1.32 / fut * 100, 2)

        # 5. Calculate noise
        noise = 0.0
        if self.last_price > 0:
            noise = abs(fut - self.last_price) / fut

        self.last_price = fut

        # Store IV history
        self.iv_history.append(atm_premium_pct)
        if len(self.iv_history) > 50:
            self.iv_history = self.iv_history[-50:]

        # 6. Get previous IV for spike check
        prev_premium_pct = self.iv_history[-2] if len(
            self.iv_history) >= 2 else atm_premium_pct

        # 7. AI decision with real VIX
        real_vix = self.market_data.vix_value
        ai_allowed = self.global_ai.allow_entry(atm_premium_pct,
            prev_premium_pct, noise,
            real_vix, expiry_str)  # Expiry bhi pass karo

        if not ai_allowed:
            LOG.info(
                f"{self.name}: AI REJECTED - Premium%:{atm_premium_pct:.2f}, "
                f"Noise:{noise*10000:.1f}bps, VIX:{real_vix:.1f}")
            return

        LOG.info(f"{self.name}: AI APPROVED - Premium%:{atm_premium_pct:.2f}, "
                 f"VIX:{real_vix:.1f}, Conf:{self.global_ai.confidence:.3f}")

        # 8. Determine strikes (EXACT SINGLE BOT LOGIC)
        buy_ce = atm - 50
        buy_pe = atm + 50
        min_otm_distance = 150

        # Find short strikes
        ce_candidates = [
            s for s in ce_premiums.keys()
            if s >= atm + min_otm_distance and ce_premiums[s] > 0
        ]
        pe_candidates = [
            s for s in pe_premiums.keys()
            if s <= atm - min_otm_distance and pe_premiums[s] > 0
        ]

        if not ce_candidates or not pe_candidates:
            LOG.warning(f"{self.name}: No valid short strikes found")
            return

        try:
            short_ce = min(ce_candidates,
                           key=lambda x: abs(ce_premiums[x] - ce_premiums.get(
                               buy_ce, 0) / 2))
            short_pe = min(pe_candidates,
                           key=lambda x: abs(pe_premiums[x] - pe_premiums.get(
                               buy_pe, 0) / 2))
        except Exception as e:
            LOG.error(f"{self.name}: Error finding short strikes: {e}")
            return

        if short_ce == buy_ce:
            short_ce = buy_ce + 50
        if short_pe == buy_pe:
            short_pe = buy_pe - 50

        LOG.info(f"{self.name}: Strikes - Buy: {buy_ce}CE/{buy_pe}PE, "
                 f"Short: {short_ce}CE/{short_pe}PE")

        # 9. Place orders
        LOG.info(f"{self.name}: Placing 4 orders...")

        orders = []
        orders.append(
            self.place_order('B', self.buy_qty, buy_ce, 'C',
                             expiry_str))  # BUY CE
        orders.append(
            self.place_order('B', self.buy_qty, buy_pe, 'P',
                             expiry_str))  # BUY PE
        orders.append(
            self.place_order('S', self.sell_qty, short_ce, 'C',
                             expiry_str))  # SELL CE
        orders.append(
            self.place_order('S', self.sell_qty, short_pe, 'P',
                             expiry_str))  # SELL PE

        # Check if all orders completed
        not_complete = [o for o in orders if o.get("status") != "COMPLETE"]

        if not_complete:
            # Partial fill - reverse filled orders
            LOG.warning(
                f"{self.name}: Partial fill ({len(not_complete)} failed), reversing..."
            )

            filled_orders = [
                o for o in orders if o.get("status") == "COMPLETE"
            ]
            for i, order in enumerate(filled_orders):
                try:
                    if i == 0:  # BUY CE
                        self.place_order('S', self.buy_qty, buy_ce, 'C',
                                         expiry_str)
                    elif i == 1:  # BUY PE
                        self.place_order('S', self.buy_qty, buy_pe, 'P',
                                         expiry_str)
                    elif i == 2:  # SELL CE
                        self.place_order('B', self.sell_qty, short_ce, 'C',
                                         expiry_str)
                    elif i == 3:  # SELL PE
                        self.place_order('B', self.sell_qty, short_pe, 'P',
                                         expiry_str)
                except Exception as e:
                    LOG.error(f"{self.name}: Reverse order error: {e}")

            # Lock entry for 30 minutes
            lock_time = (now_ist() + timedelta(minutes=30)).isoformat()
            self.state["entry_lock_until"] = lock_time
            self.save_state()

            email_manager.send_admin_alert(
                self.name, "ENTRY ABORTED - Partial Fill",
                f"Orders failed: {len(not_complete)}/{len(orders)}\n"
                f"Locked until: {lock_time}\n"
                f"NIFTY: {fut:.0f}\n"
                f"Strikes: {buy_ce}CE/{buy_pe}PE | Short {short_ce}CE/{short_pe}PE"
            )
            return

        # 10. Entry successful - update state
        buy_ce_prem = orders[0].get("avg_price", ce_premiums.get(buy_ce, 0))
        buy_pe_prem = orders[1].get("avg_price", pe_premiums.get(buy_pe, 0))
        sell_ce_prem = orders[2].get("avg_price", ce_premiums.get(short_ce, 0))
        sell_pe_prem = orders[3].get("avg_price", pe_premiums.get(short_pe, 0))

        entry_combined = buy_ce_prem + buy_pe_prem

        self.state.update({
            "position_open":
            True,
            "current_expiry":
            expiry_str,
            "buy_ce_strike":
            buy_ce,
            "buy_pe_strike":
            buy_pe,
            "short_ce_strike":
            short_ce,
            "short_pe_strike":
            short_pe,
            "entry_combined_premium":
            round(entry_combined, 2),
            "entry_time":
            now_ist().isoformat(),
            "entry_nifty":
            fut,
            "buy_ce_premium":
            round(buy_ce_prem, 2),
            "buy_pe_premium":
            round(buy_pe_prem, 2),
            "sell_ce_premium":
            round(sell_ce_prem, 2),
            "sell_pe_premium":
            round(sell_pe_prem, 2),
            "current_mtm":
            0.0,
            "real_vix_at_entry":
            round(real_vix, 2),
            "ai_confidence_at_entry":
            round(self.global_ai.confidence, 2),
            "exit_pending":
            False,
            "last_action":
            f"Entry @ {fut:.0f}",
            "last_action_time":
            now_ist().isoformat()
        })

        self.save_state()

        # Send notifications
        entry_details = f"""
• NIFTY Future: ₹{fut:,.0f}
• India VIX: {real_vix:.1f}
• Net Premium: ₹{entry_combined:.2f}
• AI Confidence: {self.global_ai.confidence:.1%}

📈 LONG POSITIONS:
• {buy_ce}CE @ ₹{buy_ce_prem:.2f}
• {buy_pe}PE @ ₹{buy_pe_prem:.2f}

📉 SHORT POSITIONS:
• {short_ce}CE @ ₹{sell_ce_prem:.2f}
• {short_pe}PE @ ₹{sell_pe_prem:.2f}

⚙️ CONFIG:
• Units: {self.units}
• Quantity: {self.buy_qty}/{self.sell_qty}
• Max Loss: ₹{self.max_loss_value:,.0f}
• Trade Mode: {self.trade_mode.upper()}
"""
        email_manager.send_admin_alert(self.name,
                                       f"ENTRY - ₹{entry_combined:.2f}",
                                       entry_details)

        LOG.info(f"{self.name}: ENTRY EXECUTED SUCCESSFULLY")


# ====================== HEALTH MONITOR ======================
class HealthMonitor:
    """System health monitoring"""

    def __init__(self, engine):
        self.engine = engine
        self.metrics = {}
        self.last_alert_time = 0
        self.alert_cooldown = 300  # 5 minutes

    def check_health(self):
        """Check system health metrics"""
        metrics = {
            "timestamp": now_ist().isoformat(),
            "system": self._check_system(),
            "api": self._check_api(),
            "market_data": self._check_market_data(),
            "clients": self._check_clients(),
            "memory": self._check_memory(),
            "disk": self._check_disk()
        }

        self.metrics = metrics

        # Check for critical issues
        critical = []

        if not metrics["api"]["connected"]:
            critical.append("API disconnected")

        if metrics["market_data"]["stale"]:
            critical.append("Market data stale")

        if metrics["memory"]["usage_percent"] > 90:
            critical.append(
                f"High memory usage: {metrics['memory']['usage_percent']:.1f}%"
            )

        if metrics["disk"]["usage_percent"] > 90:
            critical.append(
                f"High disk usage: {metrics['disk']['usage_percent']:.1f}%")

        # Send alert if critical issues
        if critical and (time.time() -
                         self.last_alert_time) > self.alert_cooldown:
            details = "\n".join([f"• {issue}" for issue in critical])
            email_manager.send_admin_alert(
                "SYSTEM", "HEALTH ALERT",
                f"Critical system issues detected:\n\n{details}\n\n"
                f"Time: {now_ist().strftime('%H:%M:%S')}")
            self.last_alert_time = time.time()

        return metrics

    def _check_system(self):
        """Check system metrics"""
        return {
            "uptime": time.time() - psutil.boot_time(),
            "load_avg":
            os.getloadavg() if hasattr(os, 'getloadavg') else [0, 0, 0]
        }

    def _check_api(self):
        """Check API connection"""
        if not self.engine.api:
            return {"connected": False, "latency": 0}

        try:
            start = time.time()
            # Simple API call to test connectivity
            quotes = self.engine.api.get_quotes(exchange="NSE", token="26000")
            latency = (time.time() - start) * 1000  # ms

            return {"connected": bool(quotes), "latency": round(latency, 1)}
        except:
            return {"connected": False, "latency": 0}

    def _check_market_data(self):
        """Check market data freshness"""
        if not self.engine.market_data:
            return {"stale": True, "age": 9999}

        age = time.time() - self.engine.market_data.last_update
        return {
            "stale": age > 30,  # More than 30 seconds old
            "age": round(age, 1),
            "nifty": self.engine.market_data.nifty_ltp,
            "vix": self.engine.market_data.vix_value
        }

    def _check_clients(self):
        """Check client status"""
        clients = list(self.engine.clients.values())

        active = sum(1 for c in clients if c.bot_active)
        positions = sum(1 for c in clients if c.state["position_open"])
        errors = sum(1 for c in clients if c.consecutive_errors > 0)

        return {
            "total": len(clients),
            "active": active,
            "positions": positions,
            "errors": errors
        }

    def _check_memory(self):
        """Check memory usage"""
        mem = psutil.virtual_memory()
        return {
            "total_gb": round(mem.total / (1024**3), 1),
            "used_gb": round(mem.used / (1024**3), 1),
            "usage_percent": mem.percent
        }

    def _check_disk(self):
        """Check disk usage"""
        disk = psutil.disk_usage('/')
        return {
            "total_gb": round(disk.total / (1024**3), 1),
            "used_gb": round(disk.used / (1024**3), 1),
            "usage_percent": disk.percent
        }

    def get_summary(self):
        """Get health summary"""
        return {
            "status":
            "HEALTHY" if all([
                self.metrics.get("api", {}).get("connected", False),
                not self.metrics.get("market_data", {}).get("stale", True),
                self.metrics.get("memory", {}).get("usage_percent", 0) < 90,
                self.metrics.get("disk", {}).get("usage_percent", 0) < 90
            ]) else "WARNING",
            "clients":
            self.metrics.get("clients", {}),
            "market_data":
            self.metrics.get("market_data", {}),
            "timestamp":
            self.metrics.get("timestamp")
        }


# ====================== DASHBOARD ======================
def display_dashboard(engine, health_monitor, global_ai):
    """Display real-time dashboard"""
    os.system('cls' if os.name == 'nt' else 'clear')

    now = now_ist()
    ai_summary = global_ai.get_summary()
    health_summary = health_monitor.get_summary()

    print("=" * 120)
    print(
        f"🤖 FINSUTRA MULTI-CLIENT ENGINE v4.0 | {now.strftime('%d %b %Y | %A | %H:%M:%S')} IST"
    )
    print("=" * 120)

    # System Status
    print(f"📊 SYSTEM: {health_summary['status']} | "
          f"🔄 API: {'✅' if engine.api else '❌'} | "
          f"💾 MongoDB: {'✅' if mongo_manager.connected else '❌'}")

    # Market Data
    market_data = health_monitor.metrics.get("market_data", {})
    print(f"📈 MARKET: NIFTY ₹{market_data.get('nifty', 0):,.0f} | "
          f"VIX {market_data.get('vix', 0):.1f} | "
          f"Age: {market_data.get('age', 0):.1f}s")

    # AI Status
    print(f"🧠 AI: Confidence {ai_summary['confidence']:.3f} | "
          f"Win Rate {ai_summary['win_rate']:.3f} | "
          f"Recent {ai_summary['recent_win_rate']:.3f} | "
          f"Trades {ai_summary['total_trades']}")

    print("=" * 120)

    # Clients Summary
    clients = list(engine.clients.values())
    active_clients = [c for c in clients if c.bot_active]
    open_positions = [c for c in clients if c.state['position_open']]
    errored_clients = [c for c in clients if c.consecutive_errors > 0]

    print(f"👥 CLIENTS: {len(clients)} total | "
          f"🟢 Active: {len(active_clients)} | "
          f"🔴 Positions: {len(open_positions)} | "
          f"⚠️ Errors: {len(errored_clients)}")

    print("-" * 120)

    # Detailed Client Status
    print(
        f"{'CLIENT':<20} {'STATUS':<8} {'MODE':<8} {'POSITION':<12} {'UNITS':<6} {'MTM':<12} {'LIFETIME':<12}"
    )
    print("-" * 120)

    for client in sorted(clients, key=lambda x: x.name):
        status = "🟢 ACTIVE" if client.bot_active else "⏸️ PAUSED"
        mode = client.trade_mode.upper()
        position = "🔴 OPEN" if client.state['position_open'] else "🟢 FLAT"
        mtm = f"₹{client.state.get('current_mtm', 0):+,.0f}"
        lifetime = f"₹{client.state.get('realized_pnl', 0):+,.0f}"

        print(f"{client.name:<20} {status:<8} {mode:<8} {position:<12} "
              f"{client.units:<6} {mtm:<12} {lifetime:<12}")

        # Show position details if open
        if client.state['position_open']:
            ce_strike = client.state.get('buy_ce_strike', 0)
            pe_strike = client.state.get('buy_pe_strike', 0)
            premium = client.state.get('entry_combined_premium', 0)

            print(f"    📍 Strikes: {ce_strike}CE/{pe_strike}PE | "
                  f"Premium: ₹{premium:.2f} | "
                  f"Expiry: {client.state.get('current_expiry', 'N/A')}")

    print("=" * 120)
    print(
        "📋 Commands: [R] Refresh | [S] Start All | [P] Pause All | [M] Monthly Reports | [Q] Quit"
    )
    print("=" * 120)


# ====================== MAIN ENGINE ======================
class MultiClientTradingEngine:
    """Main trading engine"""

    def __init__(self):
        self.api = None
        self.market_data = None
        self.global_ai = GlobalAIManager()
        self.clients = {}
        self.health_monitor = None
        self.running = False
        self.engine_lock = Lock()
        self.last_monthly_report = None

        # Create directories
        self.clients_dir = Path("clients")
        self.clients_dir.mkdir(exist_ok=True)

        self.trades_dir = Path("trades")
        self.trades_dir.mkdir(exist_ok=True)

        # Load existing clients
        self._load_clients()

        LOG.info(f"Engine initialized with {len(self.clients)} clients")

    def _load_clients(self):
        """Load all clients from directory"""
        client_dirs = [d for d in self.clients_dir.iterdir() if d.is_dir()]

        for client_dir in client_dirs:
            client_id = client_dir.name
            try:
                client = TradingClient(client_id, client_dir, self.market_data,
                                       self.global_ai)
                self.clients[client_id] = client
            except Exception as e:
                LOG.error(f"Failed to load client {client_id}: {e}")

    def init_api(self):
        """Initialize Shoonya API"""
        if not SHOONYA_AVAILABLE:
            LOG.error(
                "NorenApi not available. Install with: pip install NorenRestApiPy"
            )
            return False

        try:
            self.api = NorenApi(host="https://api.shoonya.com/NorenWClientTP/",
                                websocket='wss://api.shoonya.com/NorenWSTP/')

            # Get credentials
            user_id = os.getenv("USER_ID", "")
            password = os.getenv("PASSWORD", "")
            api_key = os.getenv("API_KEY", "")
            totp_secret = os.getenv("TOTP_SECRET", "")
            vendor_code = os.getenv("VENDOR_CODE", "")

            if not all([user_id, password, api_key, totp_secret, vendor_code]):
                LOG.error(
                    "Missing Shoonya credentials in environment variables")
                return False

            # Generate TOTP
            totp = pyotp.TOTP(totp_secret).now()

            # Login
            login = self.api.login(userid=user_id,
                                   password=password,
                                   twoFA=totp,
                                   vendor_code=vendor_code,
                                   api_secret=api_key,
                                   imei="abc1234")

            if login and login.get("stat") == "Ok":
                LOG.info("✅ Shoonya API Login Successful")

                # Initialize market data hub
                self.market_data = MarketDataHub(self.api)

                # Update clients with market data
                for client in self.clients.values():
                    client.market_data = self.market_data

                # Initialize health monitor
                self.health_monitor = HealthMonitor(self)

                return True
            else:
                LOG.error("❌ Shoonya API Login Failed")
                return False

        except Exception as e:
            LOG.error(f"❌ API Initialization Failed: {e}")
            return False

    def add_client(self, client_config: Dict) -> str:
        """Add a new client"""
        client_id = client_config.get("client_id",
                                      f"client_{len(self.clients)+1:03d}")
        client_dir = self.clients_dir / client_id
        client_dir.mkdir(exist_ok=True)

        # Save config
        config_file = client_dir / "config.json"
        client_config['client_id'] = client_id
        client_config['created_at'] = now_ist().isoformat()
        client_config['updated_at'] = now_ist().isoformat()

        with open(config_file, 'w') as f:
            json.dump(client_config, f, indent=4)

        # Create client object
        try:
            client = TradingClient(client_id, client_dir, self.market_data,
                                   self.global_ai)
            self.clients[client_id] = client

            LOG.info(f"✅ Client added: {client.name}")

            email_manager.send_admin_alert(
                "SYSTEM", "NEW CLIENT ADDED",
                f"Client: {client.name}\nID: {client_id}\n"
                f"Units: {client.units}\nMode: {client.trade_mode.upper()}\n"
                f"Email: {client.email or 'Not set'}")

            return client_id

        except Exception as e:
            LOG.error(f"Failed to add client {client_id}: {e}")
            return ""

    def send_monthly_reports(self):
        """Send monthly reports to all clients"""
        now = now_ist()

        # Calculate previous month
        if now.day == 1:
            # First day of month - use previous month
            prev_month = (now.replace(day=1) - timedelta(days=1))
        else:
            # Use current month for partial reports
            prev_month = now.replace(day=1)

        prev_month_str = prev_month.strftime("%Y-%m")
        prev_month_name = prev_month.strftime("%B %Y")

        LOG.info(f"Sending monthly reports for {prev_month_name}")

        reports_sent = 0
        for client in self.clients.values():
            if not client.email:
                continue

            try:
                # Get monthly stats
                stats = mongo_manager.get_monthly_stats(
                    client.client_id, prev_month_str)

                # Add client-specific data
                stats.update({
                    "ai_confidence": self.global_ai.confidence,
                    "risk_percent": client.risk_percent,
                    "client_name": client.name
                })

                # Send report
                if email_manager.send_client_report(client.name, client.email,
                                                    prev_month_name, stats):
                    reports_sent += 1
                    LOG.info(f"Monthly report sent to {client.name}")

                # Small delay to avoid rate limiting
                time.sleep(1)

            except Exception as e:
                LOG.error(f"Failed to send report to {client.name}: {e}")

        LOG.info(f"Monthly reports: {reports_sent}/{len(self.clients)} sent")

        # Notify admin
        if reports_sent > 0:
            email_manager.send_admin_alert(
                "SYSTEM", "MONTHLY REPORTS SENT",
                f"Reports sent: {reports_sent} clients\n"
                f"Month: {prev_month_name}\n"
                f"Time: {now.strftime('%H:%M:%S IST')}")

        self.last_monthly_report = now.date().isoformat()

    def _check_new_clients(self):
        """Check for new client directories"""
        existing = set(self.clients.keys())
        current = {d.name for d in self.clients_dir.iterdir() if d.is_dir()}

        new_clients = current - existing
        for client_id in new_clients:
            client_dir = self.clients_dir / client_id
            try:
                client = TradingClient(client_id, client_dir, self.market_data,
                                       self.global_ai)
                self.clients[client_id] = client
                LOG.info(f"✅ New client detected: {client.name}")
            except Exception as e:
                LOG.error(f"Failed to load new client {client_id}: {e}")

    def run(self):
        """Main engine loop"""
        LOG.info("🚀 Starting FINSUTRA Multi-Client Engine v4.0")

        print("\n" + "=" * 80)
        print("🤖 FINSUTRA MULTI-CLIENT TRADING ENGINE v4.0")
        print("✅ Master Bot Exact Logic")
        print("✅ Multi-Client Support")
        print("✅ Global AI Learning")
        print("✅ Health Monitoring")
        print("✅ Monthly Auto-Reports")
        print("✅ MongoDB + JSON Fallback")
        print("=" * 80 + "\n")

        # Initialize API
        if not self.init_api():
            LOG.error("Failed to initialize API. Exiting.")
            return

        self.running = True
        last_dashboard_update = 0
        last_health_check = 0
        last_client_check = 0

        # Send startup notification
        email_manager.send_admin_alert(
            "SYSTEM", "ENGINE STARTED",
            f"FINSUTRA Multi-Client Engine v4.0 started successfully.\n"
            f"Clients: {len(self.clients)}\n"
            f"Time: {now_ist().strftime('%H:%M:%S IST')}\n"
            f"Market Open: {'Yes' if is_market_open() else 'No'}")

        LOG.info(f"✅ Engine started with {len(self.clients)} clients")

        try:
            while self.running:
                current_time = time.time()
                now = now_ist()

                # 1. Monthly Report Trigger (1st of month after 4 PM)
                if (now.day == 1 and now.hour >= 16 and
                    (not self.last_monthly_report
                     or self.last_monthly_report != now.date().isoformat())):

                    LOG.info("Triggering monthly reports...")
                    self.send_monthly_reports()

                # 2. Update market data
                if self.market_data:
                    self.market_data.update_all()

                # 3. Process each client
                for client in list(self.clients.values()):
                    try:
                        client.process()
                    except Exception as e:
                        LOG.error(
                            f"Error processing client {client.name}: {e}")
                        client.consecutive_errors += 1

                # 4. Health check every 60 seconds
                if current_time - last_health_check >= 60:
                    if self.health_monitor:
                        self.health_monitor.check_health()
                    last_health_check = current_time

                # 5. Check for new clients every 5 minutes
                if current_time - last_client_check >= 300:
                    self._check_new_clients()
                    last_client_check = current_time

                # 6. Update dashboard every 30 seconds
                if current_time - last_dashboard_update >= 30:
                    if self.market_data and self.health_monitor:
                        display_dashboard(self, self.health_monitor,
                                          self.global_ai)
                    last_dashboard_update = current_time

                # 7. Sleep to prevent high CPU usage
                time.sleep(1)

        except KeyboardInterrupt:
            LOG.info("\n🛑 Engine stopped by user")
        except Exception as e:
            LOG.error(f"🚨 Engine runtime error: {e}")
            import traceback
            traceback.print_exc()
        finally:
            self.stop()

    def stop(self):
        """Stop the engine gracefully"""
        self.running = False
        LOG.info("🛑 Engine stopping...")

        # Save all client states
        for client in self.clients.values():
            try:
                client.save_state()
            except:
                pass

        # Save global AI
        self.global_ai.save_data()

        # Send shutdown notification
        email_manager.send_admin_alert(
            "SYSTEM", "ENGINE STOPPED",
            f"FINSUTRA Multi-Client Engine v4.0 stopped.\n"
            f"Time: {now_ist().strftime('%H:%M:%S IST')}\n"
            f"Active clients: {sum(1 for c in self.clients.values() if c.bot_active)}\n"
            f"Open positions: {sum(1 for c in self.clients.values() if c.state['position_open'])}"
        )

        LOG.info("✅ Engine shutdown complete")


# ====================== SAMPLE CLIENT CREATION ======================
def create_sample_clients(engine: MultiClientTradingEngine):
    """Create sample clients for testing"""
    sample_configs = [
        {
            "name": "Ramesh Kumar",
            "email": "",  # Add actual email for notifications
            "units": 1,
            "bot_active": True,
            "paper_trade": True,
            "trade_mode": "virtual"
        },
        {
            "name": "Suresh Patel",
            "email": "",  # Add actual email for notifications
            "units": 2,
            "bot_active": True,
            "paper_trade": True,
            "trade_mode": "virtual"
        },
        {
            "name": "Amit Sharma",
            "email": "",  # Add actual email for notifications
            "units": 1,
            "bot_active": False,  # Inactive by default
            "paper_trade": False,
            "trade_mode": "live"
        }
    ]

    for config in sample_configs:
        engine.add_client(config)

    LOG.info(f"Created {len(sample_configs)} sample clients")


# ====================== MAIN ======================
if __name__ == "__main__":
    try:
        # Create engine
        engine = MultiClientTradingEngine()

        # Create samples if no clients
        if len(engine.clients) == 0:
            LOG.info("No clients found. Creating sample clients...")
            create_sample_clients(engine)
            LOG.info(
                "Sample clients created. Edit config.json files to customize.")

        # Run engine
        engine.run()

    except Exception as e:
        LOG.error(f"🚨 Fatal error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

    print("\n👋 FINSUTRA Engine Shutdown Complete")
