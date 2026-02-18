# test_future.py
import os
import json
import time
import pyotp
from datetime import datetime, date
from NorenRestApiPy.NorenApi import NorenApi
from dotenv import load_dotenv

load_dotenv()

def test_jan_future():
    # Initialize API
    api = NorenApi(
        host="https://api.shoonya.com/NorenWClientTP/",
        websocket='wss://api.shoonya.com/NorenWSTP/'
    )

    # Login
    user_id = os.getenv("USER_ID", "")
    password = os.getenv("PASSWORD", "")
    api_key = os.getenv("API_KEY", "")
    totp_secret = os.getenv("TOTP_SECRET", "")
    vendor_code = os.getenv("VENDOR_CODE", "")

    totp = pyotp.TOTP(totp_secret).now()
    res = api.login(
        userid=user_id,
        password=password,
        twoFA=totp,
        vendor_code=vendor_code,
        api_secret=api_key,
        imei="abc1234"
    )

    print("Testing January future...")

    # Test direct symbol that worked before
    symbol = "NIFTY27JAN26F"
    print(f"\n1. Direct LTP for {symbol}:")
    try:
        # Search
        res = api.searchscrip(exchange="NFO", searchtext=symbol)
        if res and res.get('values'):
            token = res['values'][0]['token']
            print(f"   Found token: {token}")

            # Get quote
            q = api.get_quotes(exchange="NFO", token=token)
            ltp = q.get('lp') or q.get('ltp') or 0
            print(f"   LTP: {ltp}")
        else:
            print(f"   Not found!")
    except Exception as e:
        print(f"   Error: {e}")

    print(f"\n2. Searching 'NIFTYJAN26':")
    try:
        res = api.searchscrip(exchange="NFO", searchtext="NIFTYJAN26")
        if res and res.get('values'):
            print(f"   Found {len(res['values'])} results:")
            for item in res['values'][:5]:
                tsym = item.get('tsym', '')
                token = item.get('token', '')
                print(f"   - {tsym} (token: {token})")
        else:
            print(f"   No results")
    except Exception as e:
        print(f"   Error: {e}")

if __name__ == "__main__":
    test_jan_future()