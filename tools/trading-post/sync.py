"""Generate the public catalog from a Seller Hub export or the authorized eBay API."""

import argparse
import base64
import csv
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import re
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "assets" / "trading-post-inventory.js"
NS = {"e": "urn:ebay:apis:eBLBaseComponents"}
SELLER = "scottstradingpost"


def listing(item_id, title, price, currency, condition, category="", photo=""):
    item_id = item_id.strip()
    title = title.strip()
    if not re.fullmatch(r"[0-9]{9,15}", item_id) or not title:
        raise ValueError("A listing has an invalid item number or title.")
    amount = Decimal(price)
    if not amount.is_finite() or amount < 0 or not re.fullmatch(r"[A-Z]{3}", currency):
        raise ValueError("A listing has an invalid price or currency.")
    image = urlsplit(photo)
    return {
        "id": item_id, "title": title, "price": str(amount), "currency": currency,
        "condition": condition.strip(), "category": category.strip(),
        "image": photo if image.scheme == "https" and image.hostname == "i.ebayimg.com" and not image.username else "",
    }


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.DictReader(source)
        required = {"Item number", "Title", "Current price", "Currency", "Condition", "Available quantity"}
        if not required.issubset(rows.fieldnames or ()):
            raise ValueError("The file is missing Active Listings report columns.")
        return [
            listing(row["Item number"], row["Title"], row["Current price"], row["Currency"],
                    row["Condition"], row.get("eBay category 1 name", ""))
            for row in rows if row["Item number"].strip() and int(row["Available quantity"]) > 0
        ]


def post(url, data, headers):
    with urlopen(Request(url, data=data, headers=headers), timeout=25) as response:
        return response.read(8_000_001)


def access_token(config):
    key = f'{config["client_id"]}:{config["client_secret"]}'.encode()
    body = urlencode({"grant_type": "refresh_token", "refresh_token": config["refresh_token"]}).encode()
    reply = post("https://api.ebay.com/identity/v1/oauth2/token", body, {
        "Authorization": "Basic " + base64.b64encode(key).decode(),
        "Content-Type": "application/x-www-form-urlencoded",
    })
    return json.loads(reply)["access_token"]


def trading_call(method, body, token):
    request = f'<?xml version="1.0" encoding="utf-8"?><{method}Request xmlns="{NS["e"]}">{body}</{method}Request>'
    reply = post("https://api.ebay.com/ws/api.dll", request.encode(), {
        "Content-Type": "text/xml; charset=utf-8",
        "User-Agent": "ScottsTradingPostWebsiteSync/1.0",
        "X-EBAY-API-CALL-NAME": method,
        "X-EBAY-API-SITEID": "0",
        "X-EBAY-API-COMPATIBILITY-LEVEL": "1489",
        "X-EBAY-API-IAF-TOKEN": token,
    })
    result = ET.fromstring(reply)
    if result.findtext("e:Ack", namespaces=NS) not in {"Success", "Warning"}:
        codes = [code.text for code in result.findall("e:Errors/e:ErrorCode", NS)
                 if code.text and code.text.isdecimal()]
        raise ValueError(f"eBay {method} failed (codes: {', '.join(codes) or 'unknown'}).")
    return result


def active_listings(config):
    token = access_token(config)
    user = trading_call("GetUser", "", token)
    if user.findtext("e:User/e:UserID", default="", namespaces=NS).casefold() != SELLER:
        raise ValueError("This eBay authorization belongs to a different seller.")

    items = []
    expected_total = None
    for page in range(1, 101):
        body = (
            "<ActiveList><Include>true</Include><Pagination>"
            f"<EntriesPerPage>100</EntriesPerPage><PageNumber>{page}</PageNumber>"
            "</Pagination></ActiveList>"
        )
        result = trading_call("GetMyeBaySelling", body, token)
        active = result.find("e:ActiveList", NS)
        if active is None:
            raise ValueError("eBay did not return an active inventory list.")
        total = int(active.findtext("e:PaginationResult/e:TotalNumberOfEntries", namespaces=NS))
        pages = int(active.findtext("e:PaginationResult/e:TotalNumberOfPages", namespaces=NS))
        if expected_total is None:
            expected_total = total
        if total != expected_total:
            raise ValueError("Inventory changed during pagination. Retry the sync.")
        for item in active.findall("e:ItemArray/e:Item", NS):
            price = item.find("e:SellingStatus/e:CurrentPrice", NS)
            items.append(listing(
                item.findtext("e:ItemID", "", NS), item.findtext("e:Title", "", NS),
                price.text if price is not None else "", price.get("currencyID", "") if price is not None else "",
                item.findtext("e:ConditionDisplayName", "", NS),
                item.findtext("e:PrimaryCategory/e:CategoryName", "", NS),
                item.findtext("e:PictureDetails/e:GalleryURL", "", NS),
            ))
        if page >= pages:
            if len(items) != expected_total:
                raise ValueError("eBay returned an incomplete inventory. Retry the sync.")
            return enrich_categories(items, token)
    raise ValueError("Inventory exceeds the job's pagination limit.")


def enrich_categories(items, token, cache_path=None):
    # GetMyeBaySelling omits PrimaryCategory. GetItem supplies the full path,
    # which keeps trading cards out of the website's Storage Finds category.
    cache_path = cache_path or Path(os.environ["LOCALAPPDATA"]) / "Scotts Trading Post" / "listing-categories.json"
    try:
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        if not isinstance(cached, dict):
            cached = {}
    except (FileNotFoundError, ValueError):
        cached = {}
    now = time.time()

    def category_for(item):
        previous = cached.get(item["id"], {})
        if (isinstance(previous, dict) and previous.get("title") == item["title"]
                and isinstance(previous.get("category"), str) and previous["category"]
                and isinstance(previous.get("checkedAt"), (int, float))
                and 0 <= now - previous["checkedAt"] < 86400):
            return item["id"], previous
        result = trading_call("GetItem", f'<ItemID>{item["id"]}</ItemID>'
                              '<OutputSelector>Item.PrimaryCategory</OutputSelector>', token)
        category = result.findtext("e:Item/e:PrimaryCategory/e:CategoryName", "", NS).strip()
        if not category:
            raise ValueError("eBay did not return a listing category. Retry the sync.")
        return item["id"], {"title": item["title"], "category": category, "checkedAt": now}

    # Only new, renamed or day-old listings need an extra API request.
    with ThreadPoolExecutor(max_workers=4) as pool:
        current = dict(pool.map(category_for, items))
    for item in items:
        item["category"] = current[item["id"]]["category"]
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=cache_path.parent, encoding="utf-8", delete=False) as temp:
        temporary = Path(temp.name)
        json.dump(current, temp)
    try:
        os.replace(temporary, cache_path)
    finally:
        temporary.unlink(missing_ok=True)
    return items


def write_catalog(items, source):
    if len({item["id"] for item in items}) != len(items):
        raise ValueError("Duplicate listing numbers. Retry with a fresh inventory.")
    public = {"updatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "source": source, "items": items}
    # JSON literals are also valid in this script; escape markup delimiters in listing text.
    data = json.dumps(public, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    with tempfile.NamedTemporaryFile(mode="w", dir=CATALOG.parent, encoding="utf-8", delete=False) as temp:
        temp_path = Path(temp.name)
        temp.write(f"window.scottsTradingPostInventory = {data};\n")
    try:
        os.replace(temp_path, CATALOG)
    finally:
        temp_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--csv", type=Path)
    source.add_argument("--ebay", action="store_true")
    args = parser.parse_args()
    try:
        if args.csv:
            items = read_csv(args.csv)
        else:
            config_path = Path(os.environ["LOCALAPPDATA"]) / "Scotts Trading Post" / "secrets" / "ebay.json"
            items = active_listings(json.loads(config_path.read_text(encoding="utf-8-sig")))
        write_catalog(items, "seller-hub-export" if args.csv else "ebay")
    except FileNotFoundError:
        parser.exit(1, "Inventory source missing. For live sync, set up the private eBay credentials first.\n")
    except HTTPError as exc:
        parser.exit(1, f"eBay request failed (HTTP {exc.code}). The public catalog was preserved.\n")
    except (URLError, TimeoutError, ET.ParseError, KeyError, InvalidOperation, TypeError, OSError):
        parser.exit(1, "Inventory could not be refreshed. The public catalog was preserved.\n")
    except ValueError as exc:
        message = str(exc) if str(exc).startswith(("eBay ", "Inventory ", "This eBay ", "Duplicate ", "The file ", "A listing ")) else "Invalid inventory or configuration."
        parser.exit(1, f"{message} The public catalog was preserved.\n")
    print(f"Wrote {len(items)} public listings.")


if __name__ == "__main__":
    main()
