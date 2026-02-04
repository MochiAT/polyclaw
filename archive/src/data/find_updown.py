import re
from gamma import get_markets

UPDOWN_RE = re.compile(r"^(btc|eth)-updown-(15m|1h|4h|1d)-\d+$", re.IGNORECASE)

def find_updown(limit=200):
    data = get_markets(limit=limit)
    hits = []
    for m in data:
        slug = (m.get("slug") or "")
        if UPDOWN_RE.match(slug):
            hits.append({
                "id": m.get("id"),
                "slug": slug,
                "title": m.get("question") or m.get("title"),
                "active": m.get("active"),
                "closed": m.get("closed"),
                "end": m.get("endDate") or m.get("end_date"),
            })
    return hits

if __name__ == "__main__":
    hits = find_updown()
    print("hits:", len(hits))
    for h in hits[:20]:
        print(h["slug"], "|", h["end"])
