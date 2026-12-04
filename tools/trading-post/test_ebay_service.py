import base64
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch, Mock
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree as ET

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
import ebay_service as service


class ServiceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for key, value in (("ROOT", self.root), ("CREDENTIALS", self.root / "secrets/ebay.json"), ("DATABASE", self.root / "oauth.sqlite3")):
            item = patch.object(service, key, value)
            item.start()
            self.addCleanup(item.stop)
        self.config = {"client_id": "test-app", "client_secret": "test-secret", "redirect_uri": "test-redirect", "seller": service.SELLER}
        service.atomic_json(service.CREDENTIALS, self.config)

    def signed_notice(self, username):
        private = ec.generate_private_key(ec.SECP256R1())
        pem = private.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
        body = json.dumps({"metadata": {"topic": "MARKETPLACE_ACCOUNT_DELETION"}, "notification": {"data": {"username": username}}}, separators=(",", ":")).encode()
        signed = private.sign(body, ec.ECDSA(hashes.SHA1()))
        header = base64.b64encode(json.dumps({"kid": "test-key", "signature": base64.b64encode(signed).decode()}).encode()).decode()
        return body, header, {"key": pem, "algorithm": "ECDSA", "digest": "SHA1"}

    def test_signed_notice_and_tampering(self):
        body, header, key = self.signed_notice("synthetic-user")
        with patch.object(service, "public_key", return_value=key):
            self.assertEqual(service.verify_notice(body, header, self.config)["notification"]["data"]["username"], "synthetic-user")
            with self.assertRaises(ValueError):
                service.verify_notice(body.replace(b"synthetic-user", b"scottstradingpost"), header, self.config)

    def test_unknown_subject_does_not_match_owner(self):
        self.assertFalse(service.subject_is_owner({"userId": "unrelated"}, self.config))
        self.assertFalse(service.subject_is_owner({}, self.config))
        self.assertTrue(service.subject_is_owner({"username": "ScottsTradingPost"}, self.config))

    def test_invalid_notice_cannot_purge_inventory(self):
        with closing(sqlite3.connect(self.root / "notifications.sqlite3")) as db:
            db.execute("CREATE TABLE pending (receipt TEXT PRIMARY KEY,received REAL,body BLOB,signature TEXT)")
            db.execute("INSERT INTO pending VALUES ('test',0,?,?)", (b'{}', 'invalid'))
            db.commit()
        with patch.object(service, "verify_notice", side_effect=ValueError("bad signature")), patch.object(service, "purge_owner") as purge:
            self.assertEqual(service.process_notifications(self.config)["rejected"], 1)
            purge.assert_not_called()

    def test_verification_outage_preserves_receipt(self):
        with closing(sqlite3.connect(self.root / "notifications.sqlite3")) as db:
            db.execute("CREATE TABLE pending (receipt TEXT PRIMARY KEY,received REAL,body BLOB,signature TEXT)")
            db.execute("INSERT INTO pending VALUES ('test',0,?,?)", (b'{}', 'test'))
            db.commit()
        with patch.object(service, "verify_notice", side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                service.process_notifications(self.config)
        with closing(sqlite3.connect(self.root / "notifications.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM pending").fetchone()[0], 1)

    def test_owner_deletion_blocks_feed_and_removes_seller_grant(self):
        service.atomic_json(self.root / "public-inventory.json", {"items": ["synthetic"]})
        service.atomic_json(self.root / "listing-categories.json", {"synthetic": "category"})
        config = dict(self.config, refresh_token="fake-refresh", eias_token="fake-id")
        service.purge_owner(config)
        self.assertTrue((self.root / "deletion-requested.json").exists())
        self.assertFalse((self.root / "public-inventory.json").exists())
        self.assertFalse((self.root / "listing-categories.json").exists())
        saved = service.read_json(service.CREDENTIALS)
        self.assertNotIn("refresh_token", saved)
        self.assertNotIn("eias_token", saved)
        self.assertNotIn("seller", saved)

    def test_callback_rejects_missing_or_expired_state_without_token_request(self):
        with patch.object(service, "token_request") as request:
            with self.assertRaises(ValueError):
                service.exchange_code("code", "made-up-state")
            request.assert_not_called()

    def test_callback_saves_refresh_only_for_correct_seller_and_prevents_replay(self):
        state = parse_qs(urlsplit(service.authorization_link()).query)["state"][0]
        module = Mock()
        module.NS = {"e": "urn:ebay:apis:eBLBaseComponents"}
        module.trading_call.return_value = ET.fromstring('<GetUserResponse xmlns="urn:ebay:apis:eBLBaseComponents"><User><UserID>scottstradingpost</UserID><EIASToken>synthetic-id</EIASToken></User></GetUserResponse>')
        with patch.object(service, "token_request", return_value={"access_token": "fake-access", "refresh_token": "fake-refresh"}), patch.object(service, "sync_module", return_value=module):
            service.exchange_code("code", state)
            with self.assertRaises(ValueError):
                service.exchange_code("code", state)
        self.assertEqual(service.read_json(service.CREDENTIALS)["refresh_token"], "fake-refresh")

    def test_failed_sync_preserves_last_good_inventory(self):
        service.atomic_json(service.CREDENTIALS, dict(self.config, refresh_token="fake-refresh"))
        feed = self.root / "public-inventory.json"
        service.atomic_json(feed, {"items": ["existing"], "syncedAt": 0})
        module = Mock()
        module.active_listings.side_effect = TimeoutError
        with patch.object(service, "sync_module", return_value=module):
            with self.assertRaises(RuntimeError):
                service.run_once(force=True)
        self.assertEqual(service.read_json(feed)["items"], ["existing"])

    def test_no_refresh_token_never_runs_inventory_api(self):
        with patch.object(service, "sync_module") as module:
            service.run_once()
            module.assert_not_called()
        self.assertEqual(service.read_json(self.root / "worker-status.json")["state"], "awaiting_seller_authorization")


if __name__ == "__main__":
    unittest.main()
