import requests

# Base pública típica del CLOB (la ajustamos si devuelve error)
CLOB_BASE = "https://clob.polymarket.com"

def get_markets(limit: int = 50, next_cursor: str | None = None):
    params = {"limit": limit}
    if next_cursor:
        params["next_cursor"] = next_cursor
    r = requests.get(f"{CLOB_BASE}/markets", params=params, timeout=20)
    r.raise_for_status()
    return r.json()

if __name__ == "__main__":
    data = get_markets(50)
    print(type(data))
    if isinstance(data, dict):
        print("keys:", list(data.keys()))
        items = data.get("data") or data.get("markets") or data.get("results") or []
        print("items:", len(items))
        for m in items[:10]:
            # imprime lo mínimo para ver formato
            print(m.get("market_id") or m.get("id"), "|", (m.get("question") or m.get("title") or m.get("market_name") or "")[:90])
