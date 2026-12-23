"""Saved sold-price comps (step 2: real sold listings).

The table lives in data/comps.json. The path can be changed with the COMPS_FILE
env var. Each row is one real sold listing:

    {
      "match": ["ruhla", "gdr"],
      "title": "Ruhla Chronograph 1970s GDR",
      "price_usd": 185.0,
      "sold_date": "2026-11-18",
      "source": "eBay sold",
      "url": "https://..."
    }

A row matches when every word in "match" appears in the watch brand, model, or
eBay search text. If at least one row matches, the working resale range comes
from those real sold prices (lowest to highest) instead of the AI guess, and the
result lists each comp with its date and source. Profit math stays in pricing.py.
"""

import json
import os
from pathlib import Path

from backend.schemas import ScanIdentification, SoldComp

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_COMPS_FILE = BASE_DIR / "data" / "comps.json"


def comps_file_path() -> Path:
    """Return the comps table path from COMPS_FILE or the default data file."""
    raw = os.getenv("COMPS_FILE", "").strip()
    return Path(raw) if raw else DEFAULT_COMPS_FILE


def load_comps_table() -> list[dict]:
    """Read the comps table. Return an empty list if the file is missing or bad."""
    path = comps_file_path()
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return data if isinstance(data, list) else []


def match_comps(ident: ScanIdentification) -> list[SoldComp]:
    """Return saved sold comps that match this watch (all keywords must match)."""
    if not ident.is_single_watch or ident.resale_working_max_usd <= 0:
        return []
    text = f"{ident.brand} {ident.model} {ident.ebay_query}".lower()
    matched: list[SoldComp] = []
    for row in load_comps_table():
        if not isinstance(row, dict):
            continue
        keywords = [str(k).lower().strip() for k in row.get("match", []) if str(k).strip()]
        price = row.get("price_usd")
        if not keywords or not all(k in text for k in keywords):
            continue
        if not isinstance(price, (int, float)) or price <= 0:
            continue
        matched.append(
            SoldComp(
                title=str(row.get("title", "Saved comp")),
                price_usd=float(price),
                sold_date=str(row.get("sold_date", "date unknown")),
                source=str(row.get("source", "saved comps table")),
                url=str(row.get("url", "")),
            )
        )
    # Newest sale first for display.
    matched.sort(key=lambda comp: comp.sold_date, reverse=True)
    return matched


def apply_saved_comps(ident: ScanIdentification) -> ScanIdentification:
    """Use saved sold comps for the working range when any match the watch."""
    comps = match_comps(ident)
    if not comps:
        return ident
    prices = [comp.price_usd for comp in comps]
    dates = sorted(comp.sold_date for comp in comps)
    source = (
        f"Saved sold comps: {len(comps)} listing(s), sold {dates[0]} to {dates[-1]} "
        "(edit data/comps.json)"
    )
    return ident.model_copy(
        update={
            "resale_working_min_usd": round(min(prices), 2),
            "resale_working_max_usd": round(max(prices), 2),
            "comps_source": source,
            "comps": comps,
        }
    )
