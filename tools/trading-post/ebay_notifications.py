"""Private durable eBay notification intake, hosted by the shared HTTPS gateway.

Acknowledgement means safely queued, not signature-verified or deletion completed.
The seller authorization step must enable processing before live inventory sync.
"""
import base64
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import time
from urllib.parse import parse_qs, urlsplit

ROUTE = "/api/scotts-trading-post/ebay/account-deletion"
ENDPOINT = "https://trev.cmforgedbyfire.com" + ROUTE
PRIVATE_ROOT = Path(os.environ["LOCALAPPDATA"]) / "Scotts Trading Post"
CONFIG = PRIVATE_ROOT / "secrets" / "notifications.json"
DATABASE = PRIVATE_ROOT / "notifications.sqlite3"
MAX_BODY = 16_384
MAX_PENDING = 10_000


def configuration():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    if config.get("endpoint") != ENDPOINT or not re.fullmatch(r"[A-Za-z0-9_-]{32,80}", config.get("verification_token", "")):
        raise ValueError("Invalid private notification configuration")
    return config


def challenge(path):
    values = parse_qs(urlsplit(path).query, keep_blank_values=True).get("challenge_code", [])
    if len(values) != 1 or not re.fullmatch(r"[A-Za-z0-9_-]{1,512}", values[0]):
        raise ValueError("Invalid challenge")
    config = configuration()
    digest = hashlib.sha256((values[0] + config["verification_token"] + ENDPOINT).encode()).hexdigest()
    return {"challengeResponse": digest}


def queue_notification(body, signature):
    if not 0 < len(body) <= MAX_BODY or not signature or len(signature) > 4096:
        raise ValueError("Invalid notification")
    # Validate shape only. Never trust a payload or perform deletion before
    # verifying its signature with an eBay public key obtained from eBay's API.
    header = json.loads(base64.b64decode(signature, validate=True))
    if not isinstance(header, dict) or not isinstance(header.get("kid"), str) or not header["kid"] or len(header["kid"]) > 512:
        raise ValueError("Invalid signature header")
    signed = base64.b64decode(header.get("signature", ""), validate=True)
    if not 32 <= len(signed) <= 512:
        raise ValueError("Invalid signature")
    payload = json.loads(body)
    if not isinstance(payload, dict) or not isinstance(payload.get("metadata"), dict) or payload["metadata"].get("topic") != "MARKETPLACE_ACCOUNT_DELETION":
        raise ValueError("Invalid topic")
    notice = payload.get("notification")
    if not isinstance(notice, dict) or not isinstance(notice.get("notificationId"), str) or not 1 <= len(notice["notificationId"]) <= 256:
        raise ValueError("Invalid notification id")
    data = notice.get("data")
    if not isinstance(data, dict) or not any(isinstance(data.get(k), str) and 0 < len(data[k]) <= 1024 for k in ("userId", "username", "eiasToken")):
        raise ValueError("Missing subject")
    # Hash both raw message and signature: a forged notificationId cannot
    # overwrite or suppress the legitimate signed message.
    receipt = hashlib.sha256(body + b"\0" + signature.encode()).hexdigest()
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DATABASE, timeout=10)) as db:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("CREATE TABLE IF NOT EXISTS pending (receipt TEXT PRIMARY KEY, received REAL NOT NULL, body BLOB NOT NULL, signature TEXT NOT NULL)")
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM pending WHERE receipt = ?", (receipt,)).fetchone():
            return
        if db.execute("SELECT COUNT(*) FROM pending").fetchone()[0] >= MAX_PENDING:
            raise RuntimeError("Queue full; sender must retry")
        db.execute("INSERT INTO pending VALUES (?, ?, ?, ?)", (receipt, time.time(), body, signature))
        db.commit()


def handle(handler):
    """Return True only for this exact route; do not alter other gateway routes."""
    if urlsplit(handler.path).path != ROUTE:
        import importlib.util
        spec = importlib.util.spec_from_file_location("ebay_service", Path(__file__).with_name("ebay_service.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        if module.handle(handler):
            return True
        return False
    try:
        if handler.command == "GET":
            response = challenge(handler.path)
            handler.send_json(200, response)
        elif handler.command == "POST":
            configuration()  # Do not acknowledge unless configured.
            if handler.headers.get_content_type() != "application/json" or handler.headers.get("Transfer-Encoding"):
                raise ValueError("JSON body required")
            length = int(handler.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY:
                raise ValueError("Invalid body length")
            handler.connection.settimeout(10)
            body = handler.rfile.read(length)
            if len(body) != length:
                raise ValueError("Incomplete body")
            queue_notification(body, handler.headers.get("X-EBAY-SIGNATURE", ""))
            handler.send_json(202, {"accepted": True})
        else:
            handler.send_json(405, {"error": "method_not_allowed"})
    except (ValueError, TypeError, UnicodeError):
        handler.send_json(400, {"error": "invalid_request"})
    except Exception:
        # Do not log bodies, signatures, subject identifiers, or configuration.
        handler.send_json(503, {"error": "temporarily_unavailable"})
    return True
