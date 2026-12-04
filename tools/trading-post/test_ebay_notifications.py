import base64
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import ebay_notifications as service


class NotificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.config = root / "config.json"
        self.config.write_text(json.dumps({"endpoint": service.ENDPOINT, "verification_token": "a" * 64}), encoding="utf-8")
        self.db = root / "queue.sqlite3"
        patches = [patch.object(service, "CONFIG", self.config), patch.object(service, "DATABASE", self.db)]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        self.body = json.dumps({"metadata": {"topic": "MARKETPLACE_ACCOUNT_DELETION"}, "notification": {"notificationId": "test-only", "data": {"username": "synthetic-test-user"}}}).encode()
        self.signature = base64.b64encode(json.dumps({"kid": "test-key", "signature": base64.b64encode(b"x" * 64).decode()}).encode()).decode()

    def test_exact_challenge_digest(self):
        result = service.challenge(service.ROUTE + "?challenge_code=hello_123")
        self.assertEqual(result["challengeResponse"], hashlib.sha256(("hello_123" + "a" * 64 + service.ENDPOINT).encode()).hexdigest())

    def test_missing_and_duplicate_challenge_rejected(self):
        for suffix in ("", "?challenge_code=", "?challenge_code=a&challenge_code=b"):
            with self.assertRaises(ValueError):
                service.challenge(service.ROUTE + suffix)

    def test_durable_queue_deduplicates_exact_retries(self):
        service.queue_notification(self.body, self.signature)
        service.queue_notification(self.body, self.signature)
        with closing(sqlite3.connect(self.db)) as db:
            rows = db.execute("SELECT body,signature FROM pending").fetchall()
        self.assertEqual(rows, [(self.body, self.signature)])

    def test_missing_signature_and_wrong_topic_are_rejected(self):
        for body, signature in ((self.body, ""), (b'{}', self.signature), (b'x' * (service.MAX_BODY + 1), self.signature)):
            with self.assertRaises(ValueError):
                service.queue_notification(body, signature)
        self.assertFalse(self.db.exists())

    def test_same_id_different_message_cannot_suppress_genuine_notice(self):
        service.queue_notification(self.body, self.signature)
        service.queue_notification(self.body.replace(b'synthetic-test-user', b'another-test-user'), self.signature)
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM pending").fetchone()[0], 2)

    def test_full_queue_fails_without_acknowledging_new_message(self):
        with patch.object(service, "MAX_PENDING", 1):
            service.queue_notification(self.body, self.signature)
            service.queue_notification(self.body, self.signature)
            with self.assertRaises(RuntimeError):
                service.queue_notification(self.body + b' ', self.signature)


if __name__ == "__main__":
    unittest.main()
