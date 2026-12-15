"""Refresh a local public price catalog using verified retail websites."""

import argparse
import hashlib
import json
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from pathlib import Path

from comparison import (EXPECTED_TITLES, candidate, canonical, read_catalogs, select_offers, seller_href)
from retail import DIRECT_SOURCES, key as retail_key, refresh_retail

KST = timezone(timedelta(hours=9))


def available_sources(item):
    listings = {o["url"]: {"seller": o["seller"], "url": o["url"]}
                for o in item.get("offers", []) if retail_key(o.get("url"))}
    for seller, url in DIRECT_SOURCES.get(item["id"], []):
        if retail_key(url):
            listings.setdefault(url, {"seller": seller, "url": url})
    return list(listings.values())


def previously_cheaper_missing(previous, fresh, checked_keys):
    """Do not discard an inaccessible cheaper quote for either price metric."""
    direct_verified = {o["url"] for o in fresh}
    item_min = min(o["price"] for o in fresh)
    total_min = min(o["price"] + o["shipping"] for o in fresh)
    for o in previous:
        if o["price"] >= item_min and o["price"] + o["shipping"] >= total_min:
            continue
        url = o.get("url") or ""
        if url not in direct_verified and not any(seller_href(url, key) for key in checked_keys):
            return True
    return False


def unusual_change(old_offers, offers):
    if not old_offers:
        return False
    old = min(o["price"] + o["shipping"] for o in old_offers)
    low = min(o["price"] + o["shipping"] for o in offers)
    if old * 0.45 <= low <= old * 2.2:
        return False
    # Independent matching seller quotes can corroborate a large change.
    corroborators = {o["seller"] for o in offers if o["price"] + o["shipping"] <= low * 1.08}
    return len(corroborators) < 2


def observe(item):
    direct = available_sources(item)
    pin = candidate(item)
    if pin not in EXPECTED_TITLES and not direct:
        return None, "no_source"
    catalog_offers, checked_keys = read_catalogs(item)
    direct_offers = refresh_retail({"offers": direct}) if direct else []
    fresh = catalog_offers + direct_offers
    if not fresh:
        return None, "unavailable"
    previous = item.get("offers", [])
    if previously_cheaper_missing(previous, fresh, checked_keys):
        return None, "unconfirmed_lower"
    if unusual_change(previous, fresh):
        return None, "price_anomaly"
    update = {"offers": select_offers(fresh)}
    if pin in checked_keys:
        update["compareUrl"] = canonical(pin)
    return update, "verified"


def summarize(items, date):
    return {
        "total": len(items),
        "online": sum(bool(x.get("online")) for x in items),
        "current": sum(x["status"] == "current" for x in items),
        "master": sum(x["status"] == "master" for x in items),
        "none": sum(x["status"] == "none" for x in items),
        "attempted": sum(x.get("lastAttemptDate") == date for x in items),
    }


@contextmanager
def commit_lock(path):
    # Temp lock is outside the project. OS releases it if a process terminates.
    lock_name = "public-catalog-" + hashlib.sha256(str(path).encode()).hexdigest() + ".lock"
    with open(Path(tempfile.gettempdir()) / lock_name, "a+b") as lock:
        if os.name == "nt":
            import msvcrt
            if lock.tell() == 0:
                lock.write(b"0")
                lock.flush()
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == "nt":
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def save_catalog(path, previous_bytes, catalog):
    with commit_lock(path):
        if path.read_bytes() != previous_bytes:
            raise RuntimeError("Catalog changed during collection. Retry with the latest file.")
        staged = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                             prefix=".catalog-", delete=False) as output:
                staged = Path(output.name)
                json.dump(catalog, output, ensure_ascii=False, indent=1)
                output.write("\n")
                output.flush()
                os.fsync(output.fileno())
            os.replace(staged, path)
        finally:
            if staged:
                staged.unlink(missing_ok=True)


def refresh(path):
    prior = path.read_bytes()
    catalog = json.loads(prior)
    items = catalog["items"]
    ids = {x["id"] for x in items}
    if not items or len(ids) != len(items):
        raise ValueError("Missing or duplicate catalog IDs")
    started = datetime.now(KST)
    day = started.date().isoformat()
    if (catalog.get("checkedDate") or "") > day:
        raise ValueError("The catalog was refreshed after this machine's current date")
    counts = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for item, (update, outcome) in zip(items, pool.map(observe, items)):
            counts[outcome] = counts.get(outcome, 0) + 1
            if outcome != "no_source":
                item["lastAttemptDate"] = day
            item.pop("lastAttemptResult", None)
            if update:
                item.update(update)
                item["date"] = day
                item["status"] = "current"
            elif (item["offers"] and item.get("date") == day
                  and item.get("status") == "current"):
                # A second run cannot invalidate a quote verified earlier today.
                item["needsReconfirmation"] = False
                item["checkResult"] = "verified"
                item["lastAttemptResult"] = outcome
                continue
            elif item["offers"]:
                item["status"] = "master"
            else:
                item["status"] = "none"
            item["needsReconfirmation"] = update is None
            item["checkResult"] = outcome
    if datetime.now(KST).date() != started.date():
        raise RuntimeError("Local date changed during price collection. Retry on the new date.")
    if "verified" not in counts:
        raise RuntimeError("All price sources were unavailable. The previous published catalog has been preserved.")
    catalog.update(revision=catalog.get("revision", 0) + 1, checkedDate=day,
                   checkedAt=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                   stats=summarize(items, day))
    save_catalog(path, prior, catalog)
    print(json.dumps({"date": day, "stats": catalog["stats"], "observations": counts}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, required=True)
    args = parser.parse_args()
    try:
        refresh(args.catalog.resolve())
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        parser.exit(1, f"Price refresh failed: {exc}\n")
