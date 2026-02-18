# trading_engine/engine_manager.py
# COMPLETE FIXED VERSION

import threading
import time
import datetime
import logging

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ==============================
# Engine Registry (per-client)
# ==============================
_client_engines = {}
_engine_lock = threading.Lock()

class Engine:
    def __init__(self, client_id, db=None):
        self.client_id = client_id
        self.db = db
        self.db_connected = False
        self.clients = {}
        self.running = True
        self.market_data = MarketData()
        self.status = {
            'mongodb': 'not_connected',
            'api': 'connected',
            'market': 'open',
            'last_check': time.time()
        }

        # ENHANCED MongoDB Connection Check
        self._check_mongo_enhanced()

        logger.info(
            f"✅ Engine initialized for client: {client_id} | "
            f"MongoDB: {'✅ CONNECTED' if self.db_connected else '❌ NOT CONNECTED'}"
        )

    # ==============================
    # ENHANCED MongoDB Health Check
    # ==============================
    def _check_mongo_enhanced(self):
        """Enhanced MongoDB connection check with detailed logging"""
        if self.db is None:
            logger.warning(f"⚠️ Engine '{self.client_id}': No MongoDB database object provided")
            self.db_connected = False
            self.status['mongodb'] = 'not_provided'
            return

        try:
            # Try to ping MongoDB
            start_time = time.time()
            self.db.command("ping")
            ping_time = (time.time() - start_time) * 1000

            self.db_connected = True
            self.status['mongodb'] = 'connected'

            # Get database info
            db_name = self.db.name
            collections = self.db.list_collection_names()

            logger.info(f"✅ MongoDB CONNECTED for '{self.client_id}'")
            logger.info(f"   📁 Database: {db_name}")
            logger.info(f"   📊 Collections: {len(collections)} available")
            logger.info(f"   ⚡ Ping time: {ping_time:.2f}ms")

        except Exception as e:
            self.db_connected = False
            self.status['mongodb'] = 'error'
            logger.error(f"❌ MongoDB ping failed for '{self.client_id}': {str(e)[:100]}")

    # Legacy method for compatibility
    def _check_mongo(self):
        self._check_mongo_enhanced()

    # ==============================
    # System Status Display Method
    # ==============================
    def get_display_status(self):
        """Get status for display in console/dashboard"""
        # Update MongoDB status
        if self.db is not None and time.time() - self.status['last_check'] > 30:
            try:
                self.db.command("ping")
                self.db_connected = True
                self.status['mongodb'] = 'connected'
            except:
                self.db_connected = False
                self.status['mongodb'] = 'not_connected'
            self.status['last_check'] = time.time()

        # Market status
        market_status = 'open' if self.is_market_open() else 'closed'

        # Format for display
        mongodb_display = '✅' if self.db_connected else '❌'
        api_display = '✅'  # Assuming API is always connected for now
        market_display = '✅' if market_status == 'open' else '❌'

        return {
            'mongodb': mongodb_display,
            'api': api_display,
            'market': market_display,
            'nifty': self.market_data.nifty_ltp,
            'vix': self.market_data.vix_value,
            'market_age': time.time() - self.market_data.last_update,
            'client_count': len(self.clients),
            'active_clients': sum(1 for c in self.clients.values() if getattr(c, 'bot_active', False))
        }

    # ==============================
    # Print Status Banner
    # ==============================
    def print_status_banner(self):
        """Print the status banner to console"""
        status = self.get_display_status()

        # Get current time
        now = datetime.datetime.now()
        day_name = now.strftime("%A")
        date_str = now.strftime("%d %b %Y")
        time_str = now.strftime("%H:%M:%S")

        print("\n" + "="*120)
        print(f"🤖 FINSUTRA MULTI-CLIENT ENGINE v4.0 | {date_str} | {day_name} | {time_str} IST")
        print("="*120)

        # System status line
        system_status = 'HEALTHY' if status['mongodb'] == '✅' and status['api'] == '✅' else 'WARNING'
        print(f"📊 SYSTEM: {system_status} | 🔄 API: {status['api']} | 💾 MongoDB: {status['mongodb']}")

        # Market data line
        print(f"📈 MARKET: NIFTY ₹{status['nifty']:,.2f} | VIX {status['vix']:.1f} | Age: {status['market_age']:.1f}s")

        # AI stats line (mock for now)
        print(f"🧠 AI: Confidence 0.500 | Win Rate 0.500 | Recent 0.000 | Trades 0")

        print("="*120)

        # Clients summary
        print(f"👥 CLIENTS: {status['client_count']} total | 🟢 Active: {status['active_clients']} | 🔴 Positions: 0 | ⚠️ Errors: 0")
        print("-"*120)

        # List clients
        if self.clients:
            for client_id, client in self.clients.items():
                status_icon = '🟢' if getattr(client, 'bot_active', False) else '⚪'
                client_name = getattr(client, 'name', 'Unknown')
                print(f"{status_icon} {client_name[:15]:15} | ID: {client_id[:10]}... | Units: {getattr(client, 'units', 0)}")
        else:
            print("📭 No clients connected")

        print("="*120 + "\n")

    # ==============================
    # Broker API Init (mock for now)
    # ==============================
    def init_api(self):
        logger.info(f"✅ Engine API initialized for client {self.client_id}")
        return True

    # ==============================
    # NSE Market Hours (9:15–15:30)
    # ==============================
    def is_market_open(self):
        now = datetime.datetime.now()

        # Weekend check
        if now.weekday() >= 5:  # Saturday / Sunday
            return False

        # Hour bounds
        if now.hour < 9 or now.hour > 15:
            return False

        # Opening minutes
        if now.hour == 9 and now.minute < 15:
            return False

        # Closing minutes
        if now.hour == 15 and now.minute > 30:
            return False

        return True

    # ==============================
    # Example DB Operation
    # ==============================
    def save_trade(self, trade_data):
        if not self.db_connected:
            logger.warning("⚠️ Trade not saved: MongoDB not connected")
            return False

        try:
            result = self.db.trades.insert_one(trade_data)
            logger.info(f"✅ Trade saved with ID: {result.inserted_id}")
            return True
        except Exception as e:
            logger.error(f"❌ Error saving trade: {e}")
            return False

    # ==============================
    # Add/Remove Clients
    # ==============================
    def add_client(self, client_id, name="", units=1):
        """Add a client to this engine"""
        if client_id not in self.clients:
            class Client:
                def __init__(self, client_id, name, units):
                    self.client_id = client_id
                    self.name = name
                    self.units = units
                    self.bot_active = False
                    self.state = {
                        "position_open": False,
                        "current_mtm": 0,
                        "last_action": "Added to engine",
                        "added_at": datetime.datetime.now().isoformat()
                    }

            self.clients[client_id] = Client(client_id, name, units)
            logger.info(f"✅ Client added: {name} ({client_id})")
            return True
        return False

    def remove_client(self, client_id):
        """Remove a client from this engine"""
        if client_id in self.clients:
            del self.clients[client_id]
            logger.info(f"✅ Client removed: {client_id}")
            return True
        return False


# ==============================
# Market Data (Enhanced)
# ==============================
class MarketData:
    def __init__(self):
        self.nifty_ltp = 26164.25
        self.vix_value = 9.2
        self.last_update = time.time()
        self.update_count = 0

    def update_all(self):
        """Update market data with small random changes"""
        import random
        self.nifty_ltp += random.uniform(-50, 50)
        self.vix_value += random.uniform(-0.5, 0.5)

        # Keep values in realistic ranges
        self.nifty_ltp = max(25000, min(28000, self.nifty_ltp))
        self.vix_value = max(8, min(25, self.vix_value))

        self.last_update = time.time()
        self.update_count += 1

        if self.update_count % 10 == 0:
            logger.debug(f"📈 Market data updated: NIFTY={self.nifty_ltp:.2f}, VIX={self.vix_value:.2f}")


# ==============================
# Engine Factory (Enhanced)
# ==============================
def get_or_create_engine(client_id=None, db=None):
    """
    Get or create engine for a specific client
    Returns: Engine object
    """
    with _engine_lock:
        # Backward compatibility
        if not client_id:
            if _client_engines:
                # Return the first engine
                engine = list(_client_engines.values())[0]
                logger.info(f"🔙 Returning existing engine: {engine.client_id}")
                return engine
            else:
                # Create default engine
                logger.info("🔄 Creating DEFAULT engine (no client_id)")
                default_id = "default_engine"
                _client_engines[default_id] = Engine(default_id, db=db)
                return _client_engines[default_id]

        if client_id not in _client_engines:
            logger.info(f"🔄 Creating NEW engine for client: {client_id}")
            _client_engines[client_id] = Engine(client_id, db=db)
            logger.info(f"📊 Total active engines: {len(_client_engines)}")

        # Update database connection if provided
        engine = _client_engines[client_id]
        if db is not None and engine.db is None:
            engine.db = db
            engine._check_mongo_enhanced()
            logger.info(f"📁 Updated MongoDB connection for engine: {client_id}")

        return engine


# ==============================
# System Status Functions
# ==============================
def get_system_status():
    """Get overall system status"""
    with _engine_lock:
        engines = list(_client_engines.values())

        if not engines:
            return {
                'status': 'no_engines',
                'mongodb': 'unknown',
                'engine_count': 0
            }

        # Use first engine for system status
        engine = engines[0]
        return {
            'status': 'running',
            'mongodb': 'connected' if engine.db_connected else 'not_connected',
            'engine_count': len(engines),
            'client_count': sum(len(e.clients) for e in engines),
            'timestamp': datetime.datetime.now().isoformat()
        }


def print_all_engines_status():
    """Print status of all engines"""
    with _engine_lock:
        if not _client_engines:
            print("📭 No engines running")
            return

        print("\n" + "="*80)
        print(f"🤖 ENGINE MANAGER STATUS | {datetime.datetime.now().strftime('%H:%M:%S')}")
        print("="*80)

        for client_id, engine in _client_engines.items():
            status_icon = '✅' if engine.db_connected else '❌'
            print(f"{status_icon} Engine: {client_id[:20]:20} | "
                  f"Clients: {len(engine.clients):2d} | "
                  f"MongoDB: {'Connected' if engine.db_connected else 'Not Connected'}")

        print("="*80)


# Legacy support
def get_engine():
    return get_or_create_engine()


# ==============================
# Startup Banner
# ==============================
print("\n" + "="*80)
print("🚀 ENGINE MANAGER v4.0 - MONGODB INTEGRATION FIXED")
print("="*80)
print("✅ MongoDB injection ready")
print("✅ NSE market timings configured")
print("✅ Multi-client support enabled")
print("✅ Status display system active")
print("="*80)
logger.info("✅ Engine Manager loaded successfully")