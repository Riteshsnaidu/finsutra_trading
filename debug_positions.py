import requests

# ------------------------------
# CONFIGURATION
# ------------------------------
BASE_URL = "http://localhost:5000"  # Replace with tumhare backend ka base URL
CLIENT_CODE = "ABC123"              # Replace with real client code
API_PATH = f"/client/api/{CLIENT_CODE}/positions"
FULL_URL = BASE_URL + API_PATH

# ------------------------------
# DEBUG FUNCTION
# ------------------------------
def debug_positions():
    print(f"🟢 Checking API: {FULL_URL}")

    try:
        response = requests.get(FULL_URL, timeout=10)
        print(f"HTTP STATUS: {response.status_code}")

        if response.status_code != 200:
            print("❌ API did not return 200 OK")
            print("Response text:", response.text)
            return

        try:
            data = response.json()
            print("✅ JSON Response received")
        except Exception as e:
            print("❌ Failed to parse JSON:", e)
            print("Raw response:", response.text)
            return

        # Check expected structure
        if not data:
            print("⚠️ Warning: Response is empty")
        elif "positions" in data:
            positions = data["positions"]
            if not positions:
                print("⚠️ No positions found in response")
            else:
                print(f"✅ {len(positions)} positions received:")
                for i, pos in enumerate(positions, 1):
                    print(f"{i}. {pos}")
        else:
            print("❌ 'positions' key not found in response JSON")
            print("Full response:", data)

    except requests.exceptions.RequestException as e:
        print("❌ Network error while fetching positions:", e)

# ------------------------------
# RUN DEBUG
# ------------------------------
if __name__ == "__main__":
    debug_positions()
