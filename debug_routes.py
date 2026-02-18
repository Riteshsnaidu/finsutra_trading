import requests

# Backend base URL
BASE_URL = "http://localhost:5000"

# Client codes jo tum use kar rahe ho
client_codes = ["ABC123", "FINS-UDIP6231"]

# Routes to check
routes_to_check = [f"/client/api/{code}/positions" for code in client_codes]

# Also check some existing routes
existing_routes = ["/client/virtual_unit_selection", "/health"]

def check_route(route):
    url = BASE_URL + route
    try:
        response = requests.get(url)
        status = response.status_code
        if status == 200:
            print(f"✅ Route exists: {route} → {status}")
            try:
                print("Response JSON:", response.json())
            except:
                print("Response text:", response.text[:200], "...")
        else:
            print(f"❌ Route NOT found: {route} → {status}")
            print("Response text:", response.text[:200], "...\n")
    except Exception as e:
        print(f"⚠️ Error accessing {route}: {e}")

if __name__ == "__main__":
    print("🔹 Checking existing backend routes:")
    for r in existing_routes:
        check_route(r)

    print("\n🔹 Checking dashboard API routes:")
    for r in routes_to_check:
        check_route(r)
