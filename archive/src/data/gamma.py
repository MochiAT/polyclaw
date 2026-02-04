import os
import requests

GAMMA_BASE_URL = os.getenv("GAMMA_BASE_URL", "https://gamma-api.polymarket.com")

def get_markets(limit: int = 10):
    url = f"{GAMMA_BASE_URL}/markets"
    r = requests.get(url, params={"limit": limit}, timeout=20)
    r.raise_for_status()
    return r.json()

if __name__ == "__main__":
    data = get_markets(5)
    print(type(data))
    try:
        print("items:", len(data))
    except Exception:
        pass
