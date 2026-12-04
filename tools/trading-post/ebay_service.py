"""Private seller authorization and public inventory for Scott's Trading Post."""
import argparse
import base64
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import hmac
import importlib.util
import json
import os
from pathlib import Path
import secrets
import sqlite3
import tempfile
import time
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError

ROOT = Path(os.environ["LOCALAPPDATA"]) / "Scotts Trading Post"
CREDENTIALS = ROOT / "secrets" / "ebay.json"
DATABASE = ROOT / "oauth.sqlite3"
BASE = "/api/scotts-trading-post"
CALLBACK = BASE + "/oauth/callback"
DECLINED = BASE + "/oauth/declined"
FEED = BASE + "/inventory"
PUBLIC_ROOT = "https://trev.cmforgedbyfire.com"
SCOPE = "https://api.ebay.com/oauth/api_scope"
SELLER = "scottstradingpost"
AGENT = "ScottsTradingPostWebsiteSync/1.0"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(value, stream, ensure_ascii=True)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def sync_module():
    spec = importlib.util.spec_from_file_location("trading_post_sync", Path(__file__).with_name("sync.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def token_request(config, values):
    credentials = (config["client_id"] + ":" + config["client_secret"]).encode()
    req = Request("https://api.ebay.com/identity/v1/oauth2/token", data=urlencode(values).encode(), headers={
        "Authorization": "Basic " + base64.b64encode(credentials).decode(),
        "Content-Type": "application/x-www-form-urlencoded", "User-Agent": AGENT,
    })
    with urlopen(req, timeout=25) as response:
        return json.load(response)


def application_token(config):
    path = ROOT / "secrets" / "app-token.json"
    if path.exists():
        cached = read_json(path)
        if cached.get("expires_at", 0) > time.time():
            return cached["access_token"]
    result = token_request(config, {"grant_type": "client_credentials", "scope": SCOPE})
    atomic_json(path, {"access_token": result["access_token"], "expires_at": time.time() + result["expires_in"] - 120})
    return result["access_token"]


def state_database():
    ROOT.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DATABASE, timeout=10)
    db.execute("PRAGMA secure_delete=ON")
    db.execute("CREATE TABLE IF NOT EXISTS states (digest TEXT PRIMARY KEY, expires REAL NOT NULL)")
    db.commit()
    return db


def authorization_link():
    config = read_json(CREDENTIALS)
    state = secrets.token_urlsafe(32)
    with closing(state_database()) as db:
        db.execute("DELETE FROM states")
        db.execute("INSERT INTO states VALUES (?,?)", (hashlib.sha256(state.encode()).hexdigest(), time.time() + 7200))
        db.commit()
    return "https://auth.ebay.com/oauth2/authorize?" + urlencode({
        "client_id": config["client_id"], "redirect_uri": config["redirect_uri"],
        "response_type": "code", "scope": SCOPE, "state": state,
    })


def exchange_code(code, state):
    if not code or not state or len(code) > 8192 or len(state) > 256:
        raise ValueError("Invalid authorization response")
    with closing(state_database()) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT expires FROM states WHERE digest=?", (hashlib.sha256(state.encode()).hexdigest(),)).fetchone()
        if not row or row[0] <= time.time():
            raise ValueError("Expired or unrecognized authorization link")
        db.execute("DELETE FROM states")
        db.commit()
    config = read_json(CREDENTIALS)
    result = token_request(config, {"grant_type": "authorization_code", "code": code, "redirect_uri": config["redirect_uri"]})
    if not result.get("refresh_token"):
        raise ValueError("No renewable authorization returned")
    sync = sync_module()
    user = sync.trading_call("GetUser", "", result["access_token"])
    seller = user.findtext("e:User/e:UserID", "", sync.NS)
    if seller.casefold() != SELLER:
        raise ValueError("Please authorize the Scott's Trading Post seller account")
    if (ROOT / "deletion-requested.json").exists():
        raise ValueError("Account deletion is pending; owner review required")
    config.update({"seller": seller, "eias_token": user.findtext("e:User/e:EIASToken", "", sync.NS),
                   "refresh_token": result["refresh_token"], "authorized_at": time.time()})
    atomic_json(CREDENTIALS, config)
    (ROOT / "secrets" / "ebay-pending.json").unlink(missing_ok=True)


def respond(handler, status, payload, html=False):
    body = payload.encode() if html else json.dumps(payload, ensure_ascii=True).encode()
    handler.send_response(status)
    handler.send_header("Content-Type", "text/html; charset=utf-8" if html else "application/json; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Referrer-Policy", "no-referrer")
    handler.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
    if urlsplit(handler.path).path == FEED:
        handler.send_header("Access-Control-Allow-Origin", "https://cmforgedbyfire.com")
        handler.send_header("Vary", "Origin")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def page(message):
    import html
    return "<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Scott's Trading Post connection</title><style>body{background:#11241c;color:#f4f2e9;font:18px/1.6 system-ui;max-width:650px;margin:12vh auto;padding:24px}h1{font-size:30px}a{color:#c7dec3}</style><h1>Scott's Trading Post</h1><p>" + html.escape(message) + "</p><p>You can close this tab and return to our chat.</p></html>"


def public_key(key_id, config):
    if not isinstance(key_id, str) or not 1 <= len(key_id) <= 512:
        raise ValueError("Invalid key identifier")
    cache_path = ROOT / "notification-keys.json"
    cache = read_json(cache_path) if cache_path.exists() else {}
    cache = {k: v for k, v in cache.items() if v["expires"] > time.time()}
    if key_id in cache:
        return cache[key_id]["value"]
    request = Request("https://api.ebay.com/commerce/notification/v1/public_key/" + quote(key_id, safe=""), headers={
        "Authorization": "Bearer " + application_token(config), "User-Agent": AGENT,
    })
    with urlopen(request, timeout=20) as response:
        result = json.load(response)
    if len(cache) >= 100:
        cache.pop(next(iter(cache)))
    cache[key_id] = {"expires": time.time() + 3600, "value": result}
    atomic_json(cache_path, cache)
    return result


def verify_notice(body, signature, config):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    header = json.loads(base64.b64decode(signature, validate=True))
    key = public_key(header["kid"], config)
    # eBay's Notification SDK specifies ECDSA / SHA-1 for this protocol.
    # Do not allow the untrusted header to select a different algorithm.
    if key.get("algorithm") != "ECDSA" or key.get("digest") != "SHA1":
        raise ValueError("Unsupported notification key")
    encoded_key = "".join(key["key"].replace("-----BEGIN PUBLIC KEY-----", "").replace("-----END PUBLIC KEY-----", "").split())
    pem = "-----BEGIN PUBLIC KEY-----\n" + encoded_key + "\n-----END PUBLIC KEY-----\n"
    verifier = serialization.load_pem_public_key(pem.encode())
    if not isinstance(verifier, ec.EllipticCurvePublicKey):
        raise ValueError("Unexpected notification key type")
    signature_bytes = base64.b64decode(header["signature"], validate=True)
    payload = json.loads(body)
    # Accept the exact signed bytes or eBay SDK JSON serialization.
    for candidate in (body, json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()):
        try:
            verifier.verify(signature_bytes, candidate, ec.ECDSA(hashes.SHA1()))
            return payload
        except InvalidSignature:
            pass
    raise ValueError("Notification signature did not verify")


def subject_is_owner(data, config):
    return any(isinstance(data.get(field), str) and bool(config.get(saved)) and
               hmac.compare_digest(data[field].casefold() if field == "username" else data[field],
                                   config[saved].casefold() if field == "username" else config[saved])
               for field, saved in (("username", "seller"), ("eiasToken", "eias_token"), ("userId", "user_id")))


def purge_owner(config):
    # The public endpoint checks this flag before reading any cached catalog.
    atomic_json(ROOT / "deletion-requested.json", {"received_at": time.time()})
    for path in (ROOT / "public-inventory.json", ROOT / "inventory-preview.json", ROOT / "listing-categories.json",
                 ROOT / "secrets" / "ebay-pending.json"):
        path.unlink(missing_ok=True)
    # App-level credentials remain to validate future notices; seller grants and
    # identifiers are removed and sync cannot restart without explicit review.
    atomic_json(CREDENTIALS, {k: config[k] for k in ("client_id", "client_secret", "redirect_uri") if k in config})
    if DATABASE.exists():
        with closing(state_database()) as db:
            db.execute("DELETE FROM states")
            db.commit()


def process_notifications(config):
    path = ROOT / "notifications.sqlite3"
    if not path.exists():
        return {"verified": 0, "rejected": 0}
    counts = {"verified": 0, "rejected": 0}
    with closing(sqlite3.connect(path, timeout=15)) as db:
        db.execute("PRAGMA secure_delete=ON")
        for receipt, body, signature in db.execute("SELECT receipt,body,signature FROM pending ORDER BY received LIMIT 100").fetchall():
            try:
                payload = verify_notice(body, signature, config)
            except ValueError:
                counts["rejected"] += 1
            except HTTPError as exc:
                if exc.code not in (400, 404):
                    raise  # Retain the notice when eBay is unavailable.
                counts["rejected"] += 1
            else:
                data = payload["notification"]["data"]
                if subject_is_owner(data, config):
                    purge_owner(config)
                # No other sellers or buyers are stored by this application.
                counts["verified"] += 1
            db.execute("DELETE FROM pending WHERE receipt=?", (receipt,))
            db.commit()
    return counts


def run_once(force=False):
    import msvcrt
    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT / "worker.lock").open("a+b") as lock:
        lock.seek(0)
        if not lock.read(1):
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return
        try:
            config = read_json(CREDENTIALS)
            notices = process_notifications(config)
            status = {"checked_at": time.time(), "notifications": notices}
            if (ROOT / "deletion-requested.json").exists():
                status["state"] = "account_deleted"
            elif not config.get("refresh_token"):
                status["state"] = "awaiting_seller_authorization"
            else:
                feed = ROOT / "public-inventory.json"
                previous = read_json(feed) if feed.exists() else {}
                last = previous.get("syncedAt", 0)
                if force or time.time() - last >= 900:
                    items = sync_module().active_listings(config)
                    if len({x["id"] for x in items}) != len(items):
                        raise ValueError("Duplicate listing IDs")
                    if (ROOT / "deletion-requested.json").exists():
                        return
                    atomic_json(feed, {"updatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                       "syncedAt": time.time(), "source": "ebay", "items": items})
                    (ROOT / "inventory-preview.json").unlink(missing_ok=True)
                    status["listings"] = len(items)
                status["state"] = "ready"
            atomic_json(ROOT / "worker-status.json", status)
        except Exception as exc:
            # Keep the last good feed. No tokens, request bodies or exception
            # messages are written into status/logs.
            atomic_json(ROOT / "worker-status.json", {"checked_at": time.time(), "state": "retry_needed", "error_type": type(exc).__name__})
            raise RuntimeError("Trading Post updater needs attention; private status saved") from None
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def handle(handler):
    path = urlsplit(handler.path).path
    if path not in (CALLBACK, DECLINED, FEED):
        return False
    if handler.command != "GET":
        respond(handler, 405, {"error": "method_not_allowed"})
        return True
    if path == FEED:
        if (ROOT / "deletion-requested.json").exists():
            respond(handler, 200, {"items": [], "source": "ebay", "unavailable": True})
        elif (ROOT / "public-inventory.json").exists():
            respond(handler, 200, read_json(ROOT / "public-inventory.json"))
        else:
            respond(handler, 503, {"error": "inventory_not_ready"})
        return True
    if path == DECLINED:
        respond(handler, 200, page("The connection was cancelled. No new access was saved."), html=True)
        return True
    try:
        values = parse_qs(urlsplit(handler.path).query)
        atomic_json(ROOT / "callback-status.json", {"received_at": time.time(), "has_code": bool(values.get("code")), "has_state": bool(values.get("state")), "state": "received"})
        if any(len(values.get(key, [])) != 1 for key in ("code", "state")):
            raise ValueError("Use the one-time eBay sign-in link supplied in our chat")
        exchange_code(values["code"][0], values["state"][0])
        atomic_json(ROOT / "callback-status.json", {"received_at": time.time(), "state": "connected"})
        respond(handler, 200, page("Connected successfully. Your renewable authorization has been saved privately. The inventory updater can now refresh your listings without another sign-in."), html=True)
    except ValueError as exc:
        atomic_json(ROOT / "callback-status.json", {"received_at": time.time(), "state": "invalid_authorization_response"})
        respond(handler, 400, page(str(exc)), html=True)
    except Exception:
        atomic_json(ROOT / "callback-status.json", {"received_at": time.time(), "state": "exchange_failed"})
        respond(handler, 503, page("The connection could not be completed. Return to our chat so we can retry it."), html=True)
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--authorize", action="store_true")
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if args.authorize:
        print(authorization_link())
    elif args.run:
        run_once(args.force)
