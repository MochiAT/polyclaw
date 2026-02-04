import os, requests

BASE = os.getenv("GAMMA_BASE_URL", "https://gamma-api.polymarket.com")

def fetch_events(limit=100, offset=0):
    params = {
        "active": "true",
        "closed": "false",
        "archived": "false",
        "limit": limit,
        "offset": offset,
        # lo importante: orden temporal (más nuevos primero)
        "order": "startTime",
        "ascending": "false",
    }
    r = requests.get(f"{BASE}/events", params=params, timeout=25)
    r.raise_for_status()
    return r.json()

def is_rolling_crypto(e: dict) -> bool:
    slug = (e.get("slug") or "").lower()
    title = (e.get("title") or e.get("question") or "").lower()
    text = slug + " " + title
    # heurística suave (no frágil)
    return (
        ("updown" in text or "up/down" in text or "up or down" in text)
        and ("btc" in text or "bitcoin" in text or "eth" in text or "ethereum" in text)
        and ("15" in text or "hour" in text or "4" in text or "day" in text or "daily" in text)
    )

def main():
    checked = 0
    hits = 0
    for page in range(0, 50):  # 50*100 = 5000 events máx
        offset = page * 100
        events = fetch_events(limit=100, offset=offset)
        if not events:
            break
        for e in events:
            checked += 1
            if is_rolling_crypto(e):
                hits += 1
                print("HIT", e.get("id"), "|", e.get("slug"), "|", (e.get("title") or e.get("question") or "")[:120])
                # imprime también markets si vienen incluidos
                ms = e.get("markets") or []
                if ms:
                    print("  markets:", len(ms), "first_market_id:", ms[0].get("id"))
        if hits >= 10:
            break
    print("checked:", checked, "hits:", hits)

if __name__ == "__main__":
    main()
