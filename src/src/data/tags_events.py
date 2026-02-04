import os
import requests

GAMMA_BASE_URL = os.getenv("GAMMA_BASE_URL", "https://gamma-api.polymarket.com")

def get_tags():
    r = requests.get(f"{GAMMA_BASE_URL}/tags", timeout=20)
    r.raise_for_status()
    return r.json()

def get_events(tag_id: int, limit: int = 50, offset: int = 0):
    params = {
        "tag_id": tag_id,
        "active": "true",
        "closed": "false",
        "limit": limit,
        "offset": offset,
    }
    r = requests.get(f"{GAMMA_BASE_URL}/events", params=params, timeout=20)
    r.raise_for_status()
    return r.json()

def main():
    tags = get_tags()
    # intenta detectar el tag de crypto
    crypto = [t for t in tags if str(t.get("name","")).lower() in ("crypto","cryptocurrency","cryptocurrencies")]
    if not crypto:
        # imprime candidatos parecidos
        print("No encontré tag 'crypto' exacto. Tags que contienen 'crypt':")
        for t in tags:
            name = str(t.get("name",""))
            if "crypt" in name.lower():
                print(t.get("id"), name)
        return

    tag = crypto[0]
    tag_id = int(tag["id"])
    print("Crypto tag:", tag_id, tag.get("name"))

    events = get_events(tag_id, limit=50, offset=0)
    print("events returned:", len(events))
    for e in events[:50]:
        print(e.get("id"), "|", (e.get("slug") or "")[:60], "|", (e.get("title") or e.get("question") or "")[:90])

if __name__ == "__main__":
    main()
