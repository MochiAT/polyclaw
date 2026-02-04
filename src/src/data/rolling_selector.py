import os
import time
from datetime import datetime, timezone
from typing import Optional, Dict
import requests

BASE = os.getenv("GAMMA_BASE_URL", "https://gamma-api.polymarket.com")

ASSETS = [a.strip() for a in os.getenv("ROLLING_ASSETS", "btc").split(",")]
TIMEFRAMES = [t.strip() for t in os.getenv("ROLLING_TIMEFRAMES", "15m").split(",")]
PREFIX = os.getenv("ROLLING_SLUG_PREFIX", "updown")

def fetch_events(limit=100, offset=0):
    params = {
        "active": "true",
        "closed": "false",
        "archived": "false",
        "limit": limit,
        "offset": offset,
        "order": "startTime",
        "ascending": "false",
    }
    r = requests.get(f"{BASE}/events", params=params, timeout=25)
    r.raise_for_status()
    return r.json()

def parse_epoch_from_slug(slug: str) -> Optional[int]:
    try:
        return int(slug.split("-")[-1])
    except Exception:
        return None

def is_candidate(e: Dict) -> bool:
    slug = (e.get("slug") or "").lower()
    if PREFIX not in slug:
        return False
    if not any(a in slug for a in ASSETS):
        return False
    if not any(t in slug for t in TIMEFRAMES):
        return False
    return True

def select_current():
    now = int(time.time())
    best = None

    for page in range(0, 50):  # hasta 5000 events
        events = fetch_events(limit=100, offset=page * 100)
        if not events:
            break

        for e in events:
            if not is_candidate(e):
                continue

            slug = e.get("slug") or ""
            end_epoch = parse_epoch_from_slug(slug)
            if not end_epoch or end_epoch <= now:
                continue

            if best is None or end_epoch < best["end_epoch"]:
                markets = e.get("markets") or []
                market_id = markets[0].get("id") if markets else None
                best = {
                    "event_id": e.get("id"),
                    "market_id": market_id,
                    "slug": slug,
                    "end_epoch": end_epoch,
                    "end_utc": datetime.fromtimestamp(end_epoch, tz=timezone.utc).isoformat(),
                }

        if best:
            break

    return best

if __name__ == "__main__":
    sel = select_current()
    if not sel:
        print("No active rolling market found.")
    else:
        print("SELECTED")
        for k, v in sel.items():
            print(f"{k}: {v}")
