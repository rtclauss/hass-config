"""Rolling daily snapshots, keyed by owner and client installation."""

DAY = 86_400_000


def prune(owners, now):
    cutoff = (now // DAY - 29) * DAY
    for clients in owners.values():
        for key, client in list(clients.items()):
            client["rows"] = [r for r in client["rows"] if cutoff <= r["at"] <= now]
            if not client["rows"] and not client["notes"] and client["updated"] < cutoff:
                del clients[key]


def replace(owners, owner, msg, now):
    """Retries replace a snapshot instead of incrementing counters."""
    clients = owners.setdefault(owner, {})
    key = msg["client"]
    if msg["revision"] <= clients.get(key, {}).get("revision", -1):
        return False
    clients[key] = {
        "label": msg["label"],
        "revision": msg["revision"],
        "updated": now,
        "notes": msg["notes"],
        "rows": msg["rows"],
    }
    prune(owners, now)
    return True
