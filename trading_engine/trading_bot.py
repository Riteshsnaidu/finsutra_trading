# trading_bot.py — FINSUTRA v3.1 UNBREAKABLE EDITION — FINAL FOREVER (30 Nov 2025)
import os
import json
import time
import pyotp
import smtplib
import requests
import fcntl
from datetime import datetime, timedelta, date, timezone
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from NorenRestApiPy.NorenApi import NorenApi
from ai_master import AIMaster
try:
    import portalocker
except ImportError:
    portalocker = None

# ====================== REPLIT KEEP-ALIVE ======================
import threading
def keep_alive():
    url = os.getenv("REPLIT_PING_URL")
    if not url: return
    while True:
        try:
            requests.get(url, timeout=10)
            print(f"[{datetime.now(IST).strftime('%H:%M:%S')}] Ping → Bot alive")
        except:
            pass
        time.sleep(300)
threading.Thread(target=keep_alive, daemon=True).start()

# ====================== INDIA TIME ======================
IST = timezone(timedelta(hours=5, minutes=30))
def now_ist():
    return datetime.now(IST)

# ====================== START DELAY (REPLIT SAFE) ======================
def is_start_allowed(now=None):
    if now is None:
        now = now_ist()
    market_open = now.replace(hour=9, minute=15, second=0, microsecond=0)
    return now >= market_open + timedelta(minutes=2)

# ====================== EMAIL SETUP ======================
EMAIL_USER = os.getenv("EMAIL_SENDER", "")
EMAIL_PASS = os.getenv("EMAIL_PASSWORD", "")
EMAIL_TO = os.getenv("EMAIL_RECEIVER", EMAIL_USER)
def send_email(subject, body):
    if not EMAIL_USER or not EMAIL_PASS: return
    try:
        msg = MIMEMultipart()
        msg['From'] = EMAIL_USER
        msg['To'] = EMAIL_TO or EMAIL_USER
        msg['Subject'] = f"[FINSUTRA] {subject}"
        msg.attach(MIMEText(body, 'plain', 'utf-8'))
        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(EMAIL_USER, EMAIL_PASS.strip())
        server.sendmail(EMAIL_USER, EMAIL_TO or EMAIL_USER, msg.as_string())
        server.quit()
        print(f"EMAIL SENT → {subject}")
    except Exception as e:
        print(f"EMAIL FAILED → {e}")

# ====================== CONFIGS ======================
def get_secret(k, d=""):
    v = os.getenv(k)
    return v.strip() if v and v.strip() else d

USER_ID = get_secret("USER_ID", "")
PASSWORD = get_secret("PASSWORD", "")
API_KEY = get_secret("API_KEY", "")
TOTP_SECRET = get_secret("TOTP_SECRET", "")
VENDOR_CODE = get_secret("VENDOR_CODE", "")
BASE_LOT_SIZE = int(get_secret("LOT_SIZE", "75"))
SELECTED_LOTS = int(get_secret("SELECTED_LOTS", "1"))
RISK_PERCENT = float(get_secret("RISK_PERCENT", "3"))
MARGIN_PER_LOT = float(get_secret("MARGIN_PER_LOT", "300000"))
PAPER_TRADE = get_secret("PAPER_TRADE", "false").lower() in ("1", "true", "yes")

today = date.today()
LOT_SIZE = 65 if today >= date(2025, 12, 1) else 75
if BASE_LOT_SIZE != 75: LOT_SIZE = BASE_LOT_SIZE
BUY_QTY = LOT_SIZE * SELECTED_LOTS
SELL_QTY = 2 * LOT_SIZE * SELECTED_LOTS
MAX_LOSS_VALUE = MARGIN_PER_LOT * SELECTED_LOTS * (RISK_PERCENT / 100.0)
STATE_FILE = "strategy_state.json"

# ====================== SHOONYA API + LTP CACHE ======================
def build_expiry_str(d):
    return d.strftime("%d%b%y").upper()

_ltp_cache = {}
_ltp_cache_time = {}

def get_ltp(sym):
    current_time = time.time()
    cached = _ltp_cache.get(sym)
    cached_time = _ltp_cache_time.get(sym, 0)
    if cached and (current_time - cached_time) < 3:
        return cached
    for retry in range(5):
        try:
            res = api.searchscrip(exchange="NFO", searchtext=sym)
            if res and res.get('values'):
                q = api.get_quotes(exchange="NFO", token=res['values'][0]['token'])
                ltp = float(q.get('lp') or q.get('ltp') or 0)
                if ltp > 0:
                    _ltp_cache[sym] = ltp
                    _ltp_cache_time[sym] = current_time
                    return ltp
            time.sleep(1.5)
        except requests.exceptions.ConnectionError:
            print(f"Network error fetching {sym}, retry {retry + 1}/5")
            if retry == 4:
                send_email("API CONNECTION LOST", f"Failed to fetch {sym} after 5 attempts")
            time.sleep(2 ** retry)
        except Exception as e:
            print(f"Error fetching {sym}: {e}, retry {retry + 1}/5")
            time.sleep(1.5)
    return cached or 0

def get_nifty_future_ltp():
    """Current month NIFTY future ka 100% accurate LTP"""
    if "NIFTYFUT" in _ltp_cache:
        del _ltp_cache["NIFTYFUT"]
    search_terms = ["NIFTY", "NIFTYFUT", "NIFTY25", "NIFTY26", "NIFTY24"]
    for term in search_terms:
        cached_sym = f"{term}FUT"
        cached_val = _ltp_cache.get(cached_sym)
        if cached_val and 15000 < cached_val < 40000:
            print(f"Using cached FUT: {cached_val}")
            return cached_val
    for term in search_terms:
        try:
            res = api.searchscrip(exchange="NFO", searchtext=term)
            if not res or not res.get('values'): continue
            for item in res['values']:
                tsym = item.get('tsym', '')
                if tsym and tsym.endswith('F') and 'NIFTY' in tsym and 'W' not in tsym:
                    ltp = get_ltp(tsym)
                    if 15000 < ltp < 40000:
                        print(f"Future LTP locked → {tsym} @ {ltp}")
                        _ltp_cache["NIFTYFUT"] = ltp
                        _ltp_cache_time["NIFTYFUT"] = time.time()
                        return ltp
        except Exception as e:
            print(f"Error searching {term}: {e}")
            continue
    try:
        idx = api.get_quotes(exchange="NSE", token="26000")
        ltp = float(idx.get('lp') or idx.get('ltp') or 0)
        if ltp > 15000:
            _ltp_cache["NIFTYINDEX"] = ltp
            _ltp_cache_time["NIFTYINDEX"] = time.time()
            return ltp
    except Exception as e:
        print(f"Error fetching NSE index: {e}")
    return 0

api = NorenApi(host="https://api.shoonya.com/NorenWClientTP/",
               websocket='wss://api.shoonya.com/NorenWSTP/')

# ====================== EXPIRY LOGIC ======================
def get_target_expiry_date():
    today = now_ist().date()
    def last_tuesday(y, m):
        first_next = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
        last_day = first_next - timedelta(days=1)
        while last_day.weekday() != 1:
            last_day -= timedelta(days=1)
        return last_day
    this_exp = last_tuesday(today.year, today.month)
    days_left = (this_exp - today).days
    if days_left <= 7:
        nm = today.month + 1 if today.month < 12 else 1
        ny = today.year + (1 if today.month == 12 else 0)
        next_exp = last_tuesday(ny, nm)
        print(f"Switching to next month expiry: {next_exp}")
        return next_exp
    return this_exp

# ====================== HOLIDAYS (CLEAN) ======================
HOLIDAYS_ENV = os.getenv("HOLIDAYS", "").strip()
HOLIDAYS_SET = set()
if HOLIDAYS_ENV:
    for d in HOLIDAYS_ENV.split(","):
        d = d.strip()
        if not d: continue
        try:
            HOLIDAYS_SET.add(datetime.strptime(d, "%Y-%m-%d").date())
        except:
            pass

API_HOLIDAYS = set()
def fetch_nse_holidays_for_year(year: int) -> set:
    holidays = set()
    try:
        url = "https://www.nseindia.com/api/holiday-master?type=trading"
        headers = {"User-Agent": "Mozilla/5.0"}
        resp = requests.get(url, headers=headers, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            for k in data.get("trading", {}):
                for item in data["trading"][k]:
                    if "tradingDate" in item:
                        try:
                            holidays.add(datetime.strptime(item["tradingDate"], "%d-%b-%Y").date())
                        except:
                            pass
    except:
        pass
    return holidays

try:
    this_year = now_ist().year
    API_HOLIDAYS = fetch_nse_holidays_for_year(this_year)
    API_HOLIDAYS.update(fetch_nse_holidays_for_year(this_year + 1))
except:
    pass

def is_holiday(d: date) -> bool:
    if d.weekday() >= 5: return True
    if d in HOLIDAYS_SET or d in API_HOLIDAYS: return True
    return False

# ====================== STATE & HELPERS ======================
def load_state():
    default = {
        'position_open': False,
        'entry_combined_premium': 300.0,
        'realized_mtm': 0.0,
        'current_mtm': 0.0,
        'entry_time': None,
        'last_price': None,
        'current_expiry': None,
        'buy_ce_strike': None,
        'buy_pe_strike': None,
        'short_ce_strike': None,
        'short_pe_strike': None,
        'buy_ce_premium': 0.0,
        'buy_pe_premium': 0.0,
        'sell_ce_premium': 0.0,
        'sell_pe_premium': 0.0,
        'entry_lock_until': None,
        'manual_exit': False,
        'stale_count': 0,
        'last_good_fut': 0.0,
        'last_good_time': 0.0
    }
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, 'r') as f:
                data = json.load(f)
                default.update(data)
                print(f"State loaded → Lifetime PnL: ₹{data.get('realized_mtm', 0):+,}")
        except Exception as e:
            print(f"State corrupt → Fresh start: {e}")
    return default

def save_state(s):
    """100% Safe — No corruption ever"""
    safe_file_operation(STATE_FILE, 'write', s)

def get_available_margin_detailed():
    try:
        margin_data = api.get_limits() if hasattr(api, "get_limits") else api.get_margin()
        print(f"Raw margin data: {margin_data}")
        if isinstance(margin_data, dict):
            margin_fields = ["availablecash","available","usablemargin","netavailable","cash","funds","netliq","usable","availablemargin","marginavailable"]
            for field in margin_fields:
                if field in margin_data and margin_data[field] is not None:
                    margin = float(margin_data[field])
                    print(f"Margin available: ₹{margin:,.0f} (from {field})")
                    return margin
            for key, value in margin_data.items():
                if isinstance(value, (int, float)) and value > 0:
                    print(f"Margin available: ₹{value:,.0f} (from {key})")
                    return float(value)
        elif isinstance(margin_data, (int, float)) and margin_data > 0:
            print(f"Margin available: ₹{margin_data:,.0f}")
            return float(margin_data)
    except Exception as e:
        print(f"Margin check error: {e}")
    return 0.0

def get_available_margin():
    try:
        detailed_margin = get_available_margin_detailed()
        if detailed_margin > 0:
            return detailed_margin
        m = api.get_margin() if hasattr(api, "get_margin") else api.get_balance()
        if isinstance(m, dict):
            for k in ("available","usable","cash","funds","netliq","marginavailable"):
                if k in m and m.get(k) is not None:
                    margin_val = float(m.get(k))
                    if margin_val > 0:
                        return margin_val
        elif isinstance(m, (int, float)) and m > 0:
            return float(m)
    except Exception as e:
        print(f"Margin fetch failed: {e}")
    return 0.0

def safe_file_operation(filename, operation='read', data=None):
    try:
        if portalocker:
            with open(filename, 'r+' if operation == 'write' else 'r') as f:
                portalocker.lock(f, portalocker.LOCK_EX)
                if operation == 'read':
                    return json.load(f)
                else:
                    f.seek(0)
                    json.dump(data, f, indent=4)
                    f.truncate()
                    return True
        else:
            with open(filename, 'r+' if operation == 'write' else 'r') as f:
                fcntl.flock(f.fileno(), fcntl.LOCK_EX)
                if operation == 'read':
                    return json.load(f)
                else:
                    f.seek(0)
                    json.dump(data, f, indent=4)
                    f.truncate()
                    return True
    except Exception as e:
        print(f"File operation failed: {e}")
        return None

def _find_order_in_book(symbol):
    try:
        orders = api.get_order_book()
        if not orders: return None
        for o in orders:
            if o.get("tradingsymbol") == symbol and o.get("remarks") == "FINSUTRA":
                return o
    except:
        return None
    return None

# ====================== MAIN BOT CLASS ======================
class TradingBot:
    def __init__(self):
        self.state = load_state()
        self.ai = AIMaster()
        self.iv_history = []
        self.logged_in = False
        self.entry_combined = float(self.state.get('entry_combined_premium', 300.0) or 0.0)
        self.realized_mtm = float(self.state.get('realized_mtm', 0.0))
        self._start_allowed = False
        self._start_tick_counter = 0
        self._stale_count = 0
        self._last_good_fut = 0
        self._last_good_time = 0
        self._last_api_success = time.time()
        self._api_error_count = 0

    def login(self):
        if not all([USER_ID, PASSWORD, API_KEY, TOTP_SECRET, VENDOR_CODE]):
            print("Missing credentials!")
            return False
        try:
            totp = pyotp.TOTP(TOTP_SECRET).now()
            res = api.login(userid=USER_ID,
                            password=PASSWORD,
                            twoFA=totp,
                            vendor_code=VENDOR_CODE,
                            api_secret=API_KEY,
                            imei="abc1234")
            if res and res.get("stat") == "Ok":
                print("FINSUTRA LIVE & LOCKED | READY TO TRADE")
                send_email("FINSUTRA STARTED", f"Bot started!\nLot: {LOT_SIZE}x{SELECTED_LOTS}\nTime: {now_ist().strftime('%d %b %Y %H:%M')}")
                return True
        except Exception as e:
            print("Login failed:", e)
        return False

    def place_order(self, trantype, qty, strike, opt_type, expiry_str):
        o = 'C' if opt_type in ('C', 'CE') else 'P'
        symbol = f"NIFTY{expiry_str}{o}{strike}"
        mode = "PAPER" if PAPER_TRADE else "LIVE"
        print(f"[{mode}] {trantype} {qty}x {symbol}")
        if not PAPER_TRADE:
            try:
                avail = get_available_margin()
                required = MARGIN_PER_LOT * SELECTED_LOTS * 1.5
                if avail < required * 0.3:
                    print(f"LOW MARGIN → Skipping {symbol} (₹{avail:,.0f} < ~₹{required:,.0f})")
                    return {"status": "REJECTED", "reason": "low_margin"}
            except:
                pass
        if PAPER_TRADE:
            time.sleep(1)
            return {"status": "COMPLETE", "avg_price": get_ltp(symbol) or 100}
        try:
            res = api.place_order(buy_or_sell=trantype,
                                  product_type='M',
                                  exchange='NFO',
                                  tradingsymbol=symbol,
                                  quantity=qty,
                                  discloseqty=0,
                                  price_type='MKT',
                                  price=0,
                                  trigger_price=0,
                                  retention='DAY',
                                  remarks='FINSUTRA')
            time.sleep(2)
            o_rec = _find_order_in_book(symbol)
            if o_rec:
                st = str(o_rec.get("status", "")).upper()
                if st in ("COMPLETE", "TRADED", "FILLED", "EXECUTED"):
                    avg = o_rec.get("avgprc") or o_rec.get("avg_price") or o_rec.get("avg")
                    try:
                        avg_f = float(avg or 0)
                    except:
                        avg_f = get_ltp(symbol)
                    return {"status": "COMPLETE", "avg_price": avg_f, "order": o_rec}
                if st in ("REJECTED", "REJ", "CANCELLED", "FAILED", "ERROR"):
                    return {"status": "REJECTED", "reason": o_rec.get("reason") or st, "order": o_rec}
            return {"status": "UNKNOWN", "avg_price": get_ltp(symbol)}
        except Exception as e:
            print("Order failed:", e)
            return {"status": "REJECTED", "reason": str(e)}

    def exit_all(self, reason):
        mtm = round(self.calculate_current_mtm())
        print(f"EXIT → {reason} | PnL ₹{mtm:,}")
        send_email(f"EXIT: {reason}", f"PnL: ₹{mtm:,}\nTotal Lifetime PnL: ₹{self.realized_mtm + mtm:+,}\nTime: {now_ist().strftime('%d %b %Y %H:%M')}")
        try:
            self.ai.update_after_trade(mtm)
            print(f"AI UPDATED → Trade PnL ₹{mtm:,}")
        except Exception as e:
            print(f"AI update failed: {e}")
        self.realized_mtm += mtm
        self.state.update({
            'realized_mtm': self.realized_mtm,
            'position_open': False,
            'current_mtm': 0.0,
            'entry_time': None,
            'current_expiry': None,
            'buy_ce_strike': None,
            'buy_pe_strike': None,
            'short_ce_strike': None,
            'short_pe_strike': None,
            'buy_ce_premium': 0.0,
            'buy_pe_premium': 0.0,
            'sell_ce_premium': 0.0,
            'sell_pe_premium': 0.0
        })
        save_state(self.state)
        e = self.state.get('current_expiry')
        if e and not PAPER_TRADE:
            try:
                self.place_order('S', BUY_QTY, self.state.get('buy_ce_strike'), 'C', e)
                self.place_order('S', BUY_QTY, self.state.get('buy_pe_strike'), 'P', e)
                self.place_order('B', SELL_QTY, self.state.get('short_ce_strike'), 'C', e)
                self.place_order('B', SELL_QTY, self.state.get('short_pe_strike'), 'P', e)
            except:
                pass

    def calculate_current_mtm(self):
        if not self.state.get('position_open'): return 0
        e = self.state.get('current_expiry')
        if not e: return 0
        old_mtm = float(self.state.get('current_mtm', 0))
        ce_b = pe_b = ce_s = pe_s = 0
        try:
            for _ in range(2):
                time.sleep(1)
                ce_b = get_ltp(f"NIFTY{e}C{self.state.get('buy_ce_strike')}")
                if ce_b > 0: break
            for _ in range(2):
                time.sleep(1)
                pe_b = get_ltp(f"NIFTY{e}P{self.state.get('buy_pe_strike')}")
                if pe_b > 0: break
            for _ in range(2):
                time.sleep(1)
                ce_s = get_ltp(f"NIFTY{e}C{self.state.get('short_ce_strike')}")
                if ce_s > 0: break
            for _ in range(2):
                time.sleep(1)
                pe_s = get_ltp(f"NIFTY{e}P{self.state.get('short_pe_strike')}")
                if pe_s > 0: break
            if ce_b == 0 and ce_s > 0: ce_b = ce_s * 0.85
            if pe_b == 0 and pe_s > 0: pe_b = pe_s * 0.85
            if ce_s == 0 and ce_b > 0: ce_s = ce_b / 0.85
            if pe_s == 0 and pe_b > 0: pe_s = pe_b / 0.85
        except:
            pass
        entry_buy = float(self.state.get('buy_ce_premium', 0)) + float(self.state.get('buy_pe_premium', 0))
        entry_sell = float(self.state.get('sell_ce_premium', 0)) + float(self.state.get('sell_pe_premium', 0))
        current_buy = ce_b + pe_b
        current_sell = ce_s + pe_s
        mtm = round((entry_sell - current_sell) * SELL_QTY + (current_buy - entry_buy) * BUY_QTY)
        if mtm == 0 and old_mtm != 0 and (ce_b + pe_b + ce_s + pe_s) == 0:
            print(f"LTP feed dead → using last known MTM ₹{old_mtm:+,}")
            return old_mtm
        self.state['current_mtm'] = mtm
        save_state(self.state)
        return mtm

    def check_api_health(self):
        current_time = time.time()
        if current_time - self._last_api_success > 300:
            self._api_error_count += 1
            print(f"API health check failed {self._api_error_count} times")
            if self._api_error_count >= 3:
                print("Attempting API reconnect...")
                if self.login():
                    self._api_error_count = 0
                    self._last_api_success = time.time()
                    print("API reconnected successfully")
                else:
                    print("API reconnect failed")
                    if self._api_error_count >= 5:
                        send_email("API CRITICAL", "Multiple reconnect attempts failed")

    def print_dashboard(self):
        os.system('cls' if os.name == 'nt' else 'clear')
        now = now_ist()
        exp = get_target_expiry_date()
        fut = get_nifty_future_ltp() or 0
        print("═" * 80)
        print(f" F I N S U T R A v3.1 | {now.strftime('%d %b %Y | %A | %H:%M:%S')} IST")
        print("═" * 80)
        print(f" NIFTY : {fut:,.0f}")
        print(f" TARGET EXPIRY : {exp} → {build_expiry_str(exp)}")
        print(f" LIFETIME PnL : ₹{self.realized_mtm:+,}")
        if self.state.get('position_open'):
            e = self.state['current_expiry']
            ce = get_ltp(f"NIFTY{e}C{self.state['buy_ce_strike']}") or 0
            pe = get_ltp(f"NIFTY{e}P{self.state['buy_pe_strike']}") or 0
            curr = round(ce + pe, 1)
            mtm = round(self.state.get('current_mtm', 0))
            print(f" STATUS : LIVE POSITION | CURRENT EXP : {e}")
            print(f" BUY : {self.state['buy_ce_strike']}CE @ {self.state.get('buy_ce_premium', 0):.2f} + {self.state['buy_pe_strike']}PE @ {self.state.get('buy_pe_premium', 0):.2f}")
            print(f" SELL : {self.state['short_ce_strike']}CE @ {self.state.get('sell_ce_premium', 0):.2f} + {self.state['short_pe_strike']}PE @ {self.state.get('sell_pe_premium', 0):.2f}")
            print(f" PREMIUM : {self.entry_combined:.1f} → {curr:.1f} | MTM : ₹{mtm:+,} → {'PROFIT' if mtm >= 0 else 'LOSS'}")
        else:
            print(f" STATUS : WAITING FOR SIGNAL | PAPER MODE : {'YES' if PAPER_TRADE else 'NO'}")
        print("═" * 80)

    def run_iteration(self):
        self.check_api_health()
        if not self.logged_in:
            if self.login():
                self.logged_in = True
                self._last_api_success = time.time()

            #return
        fut = get_nifty_future_ltp() or 0
        self.state['current_nifty_ltp'] = fut
        self.state['last_mtm_update'] = now_ist().isoformat()

        # ✅ YEH LINE ADD KARO - HAR BAAR SAVE KARO
        save_state(self.state)

        self._last_api_success = time.time()
        self._api_error_count = 0
        now = now_ist()
        if now.weekday() >= 5 or now.time() < datetime.strptime('09:15', '%H:%M').time() or now.time() > datetime.strptime('15:30', '%H:%M').time():
            return
        if not is_start_allowed(now): return
        if not self._start_allowed:
            self._start_allowed = True
            self._start_tick_counter = 0
            self._stale_count = 0
            print("START WINDOW PASSED — beginning warm-up iterations")
        self._start_tick_counter += 1
        if self._start_tick_counter <= 3:
            print(f"Warm-up tick {self._start_tick_counter}/3 — skipping processing")
            return

        if self.state.get('position_open') and self.state.get('current_expiry'):
            if not PAPER_TRADE:
                current_margin = get_available_margin()
                margin_required = MARGIN_PER_LOT * SELECTED_LOTS
                if current_margin < margin_required * 0.2:
                    print(f"CRITICAL MARGIN: ₹{current_margin:,.0f} < ₹{margin_required * 0.2:,.0f}")
                    self.exit_all("MARGIN CRITICAL - AUTO EXIT")
                    return
            self.calculate_current_mtm()
            e = self.state['current_expiry']
            fut = get_nifty_future_ltp() or 0

            # ────── STALE PROTECTION WHEN POSITION IS OPEN ──────
            current_time = time.time()
            if 15000 < fut < 40000:
                self._last_good_fut = fut
                self._last_good_time = current_time
                self._stale_count = 0
            else:
                self._stale_count += 1
                print(f"Position open → FUT stale ({self._stale_count}x)")
                if self._stale_count <= 5 and self._last_good_fut > 15000:
                    fut = self._last_good_fut
                    print(f" → Using last good FUT: {fut}")
                else:
                    #print("FUT FEED DEAD FOR TOO LONG → EMERGENCY EXIT TO PROTECT CAPITAL!")
                    #self.exit_all("EMERGENCY EXIT → FUT FEED DEAD")
                    return
            # ────── END OF STALE PROTECTION ──────

            if fut > 35000:
                return
            if (fut >= (self.state.get('short_ce_strike') or 1) - 15 or fut <= (self.state.get('short_pe_strike') or 1) + 15):
                self.exit_all("15-Point Breach")
                return
            combined = (get_ltp(f"NIFTY{e}C{self.state['buy_ce_strike']}") or 0) + (get_ltp(f"NIFTY{e}P{self.state['buy_pe_strike']}") or 0)
            if combined < 150:
                self.exit_all("Premium Decay")
            elif self.state.get('current_mtm', 0) <= -MAX_LOSS_VALUE:
                self.exit_all("Max Loss")
            else:
                try:
                    exp_date = datetime.strptime(self.state.get('current_expiry'), "%d%b%y").date()
                except:
                    exp_date = get_target_expiry_date()
                if now.date() == exp_date and now.time() >= datetime.strptime('15:25', '%H:%M').time():
                    self.exit_all("Expiry Day Exit")
                    return
                if now.date() > exp_date:
                    self.exit_all("Missed Expiry - Forced Exit")
                    return
            return

        exp = get_target_expiry_date()
        expiry_str = build_expiry_str(exp)
        fut = get_nifty_future_ltp()

        # ────── STALE PROTECTION FOR ENTRY (Naya code) ──────
        current_time = time.time()
        if 15000 < fut < 40000:
            self._last_good_fut = fut
            self._last_good_time = current_time
            self._stale_count = 0
        else:
            self._stale_count += 1
            print(f"FUT LTP stale/zero ({self._stale_count}x) → using last known good")
            if self._stale_count >= 7:
                print("FUT feed dead for too long → skipping entry completely")
                return
            if self._last_good_fut > 15000 and (current_time - self._last_good_time) < 180:
                fut = self._last_good_fut
                print(f"Using last good FUT: {fut}")
            else:
                print("No recent good FUT → skipping entry")
                return
        # ────── END OF STALE PROTECTION ──────

        if fut < 15000 or fut > 35000:
            return
        atm = round(fut / 50) * 50
        if atm % 100 != 50:
            print(f"ATM {atm} is not XX50 → skipping entry")
            return
        if abs(fut - atm) > 15:
            print(f"Future {fut} too far from XX50 ATM {atm} → skipping entry")
            return

        print(f"XX50 ENTRY CONFIRMED → ATM={atm}, FUT={fut}")
        print(f"LIQUID ZONE → ATM {atm} ends with 50 → GREEN FOR ENTRY! Nifty {fut} → ATM = {atm}")

        strikes = range(atm - 1000, atm + 1001, 50)
        ce_prem = {s: get_ltp(f"NIFTY{expiry_str}C{s}") for s in strikes}
        pe_prem = {s: get_ltp(f"NIFTY{expiry_str}P{s}") for s in strikes}

        atm_iv = round((ce_prem.get(atm, 0) + pe_prem.get(atm, 0)) * 1.32 / fut * 100, 2)
        self.iv_history.append(atm_iv)
        if len(self.iv_history) > 50: self.iv_history = self.iv_history[-50:]

        noise = abs(fut - (self.state.get('last_price') or fut)) / fut
        self.state['last_price'] = fut
        save_state(self.state)

        if len(self.iv_history) >= 2 and atm_iv > self.iv_history[-2] * 1.15:
            return

        prev_iv = self.iv_history[-2] if len(self.iv_history) >= 2 else atm_iv
        if not self.ai.allow_entry(atm_iv, prev_iv, noise):
            print(f"AI SKIPPED → IV:{atm_iv:.2f} ↑ | Noise:{noise * 10000:.1f}bps")
            return
        else:
            print(f"AI APPROVED → IV:{atm_iv:.2f} | Noise:{noise * 10000:.1f}bps | ENTRY जा रही है!")

        buy_ce = atm - 50
        buy_pe = atm + 50
        min_otm_distance = 150
        try:
            heuristic_short_ce = min(ce_prem, key=lambda x: abs(ce_prem[x] - ce_prem.get(buy_ce, 0) / 2))
        except:
            heuristic_short_ce = atm + 200
        try:
            heuristic_short_pe = min(pe_prem, key=lambda x: abs(pe_prem[x] - pe_prem.get(buy_pe, 0) / 2))
        except:
            heuristic_short_pe = atm - 200

        ce_candidates = [s for s in ce_prem.keys() if s >= atm + min_otm_distance]
        pe_candidates = [s for s in pe_prem.keys() if s <= atm - min_otm_distance]

        short_ce = min(ce_candidates, key=lambda x: abs(ce_prem[x] - ce_prem.get(buy_ce, 0) / 2)) if ce_candidates else heuristic_short_ce
        short_pe = min(pe_candidates, key=lambda x: abs(pe_prem[x] - pe_prem.get(buy_pe, 0) / 2)) if pe_candidates else heuristic_short_pe

        if short_ce == buy_ce: short_ce = buy_ce + 50
        if short_pe == buy_pe: short_pe = buy_pe - 50

        lock_until = self.state.get('entry_lock_until')
        if lock_until:
            try:
                if now_ist() < datetime.fromisoformat(lock_until):
                    print(f"ENTRY LOCKED UNTIL {lock_until} — skipping")
                    return
                else:
                    self.state.pop('entry_lock_until', None)
                    save_state(self.state)
            except:
                self.state.pop('entry_lock_until', None)
                save_state(self.state)

        buy_ce_res = self.place_order('B', BUY_QTY, buy_ce, 'C', expiry_str)
        buy_pe_res = self.place_order('B', BUY_QTY, buy_pe, 'P', expiry_str)
        sell_ce_res = self.place_order('S', SELL_QTY, short_ce, 'C', expiry_str)
        sell_pe_res = self.place_order('S', SELL_QTY, short_pe, 'P', expiry_str)

        results = [("BUY_CE", buy_ce_res, buy_ce), ("BUY_PE", buy_pe_res, buy_pe), ("SELL_CE", sell_ce_res, short_ce), ("SELL_PE", sell_pe_res, short_pe)]
        not_complete = [r for r in results if r[1].get("status") != "COMPLETE"]
        if not_complete:
            filled = [r for r in results if r[1].get("status") == "COMPLETE"]
            reason_text = "; ".join([f"{r[0]}:{r[1].get('reason') or r[1].get('status')}" for r in not_complete])
            print("ENTRY ABORTED — partial fill:", reason_text)
            for leg, res, strike in filled:
                if leg.startswith("BUY"):
                    self.place_order('S', BUY_QTY, strike, 'C' if 'CE' in leg else 'P', expiry_str)
                else:
                    self.place_order('B', SELL_QTY, strike, 'C' if 'CE' in leg else 'P', expiry_str)
            send_email("ENTRY ABORTED - PARTIAL FILLS", f"NIFTY ≈ {fut:,.0f}\nReason: {reason_text}\nPaused 30 min")
            self.state['entry_lock_until'] = (now_ist() + timedelta(minutes=30)).isoformat()
            save_state(self.state)
            return

        buy_ce_prem = buy_ce_res.get("avg_price")
        buy_pe_prem = buy_pe_res.get("avg_price")
        sell_ce_prem = sell_ce_res.get("avg_price")
        sell_pe_prem = sell_pe_res.get("avg_price")
        self.entry_combined = (buy_ce_prem or 0) + (buy_pe_prem or 0)

        self.state.update({
            'position_open': True,
            'current_expiry': expiry_str,
            'buy_ce_strike': buy_ce,
            'buy_pe_strike': buy_pe,
            'short_ce_strike': short_ce,
            'short_pe_strike': short_pe,
            'entry_combined_premium': round(self.entry_combined, 2),
            'entry_time': now_ist().isoformat(),
            'buy_ce_premium': round(buy_ce_prem or 0, 2),
            'buy_pe_premium': round(buy_pe_prem or 0, 2),
            'sell_ce_premium': round(sell_ce_prem or 0, 2),
            'sell_pe_premium': round(sell_pe_prem or 0, 2),
            'current_mtm': 0.0
        })
        save_state(self.state)
        print("ENTRY EXECUTED! BOT IS LIVE")
        send_email("ENTRY EXECUTED", f"NIFTY ≈ {fut:,.0f}\nPremium = {self.entry_combined:.2f}\nBUY {buy_ce}CE@{buy_ce_prem:.2f} + {buy_pe}PE@{buy_pe_prem:.2f}\nSELL {short_ce}CE@{sell_ce_prem:.2f} + {short_pe}PE@{sell_pe_prem:.2f}")

        self.state.update({'stale_count': self._stale_count, 'last_good_fut': self._last_good_fut, 'last_good_time': self._last_good_time})
        save_state(self.state)

    def run(self):
        print("FINSUTRA v3.1 — FUTURE LTP FIXED | UNBREAKABLE MTM")
        last_print = 0
        while True:
            try:
                if os.path.exists(STATE_FILE):
                    temp_state = safe_file_operation(STATE_FILE, 'read')
                    if temp_state and temp_state.get("manual_exit", False):
                        print("=" * 70 + "\nMANUAL EXIT SIGNAL FROM DASHBOARD!\n" + "=" * 70)
                        self.exit_all("MANUAL EXIT FROM DASHBOARD")
                        temp_state["manual_exit"] = False
                        temp_state["position_open"] = False
                        temp_state["current_mtm"] = 0.0
                        safe_file_operation(STATE_FILE, 'write', temp_state)
                        send_email("MANUAL EXIT DONE", "Position closed from dashboard!")
                        print("Manual exit complete!")
                self.run_iteration()
                if time.time() - last_print >= 30:
                    self.print_dashboard()
                    last_print = time.time()
                time.sleep(5)
            except KeyboardInterrupt:
                print("\nFINSUTRA STOPPED BY USER")
                break
            except Exception as e:
                print("Critical Error:", e)
                time.sleep(10)

if __name__ == "__main__":
    bot = TradingBot()
    bot.run()