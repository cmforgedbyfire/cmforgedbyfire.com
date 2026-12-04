import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

import sync


class CategorySyncTests(unittest.TestCase):
    def test_fetches_missing_categories_reuses_cache_and_prunes_removed_items(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory) / 'categories.json'
            cache.write_text(json.dumps({
                '111111111': {'title': 'Existing card', 'category': 'Sports Trading Cards', 'checkedAt': time.time()},
                '999999999': {'title': 'Sold item', 'category': 'Electronics', 'checkedAt': time.time()},
            }))
            items = [{'id': '111111111', 'title': 'Existing card'}, {'id': '222222222', 'title': 'Mouse'}]
            reply = ET.fromstring(f'<GetItemResponse xmlns="{sync.NS["e"]}"><Item><PrimaryCategory>'
                                  '<CategoryName>Computers:Mice</CategoryName></PrimaryCategory></Item></GetItemResponse>')
            with patch.object(sync, 'trading_call', return_value=reply) as request:
                sync.enrich_categories(items, 'test-token', cache)
                self.assertEqual(request.call_count, 1)
                self.assertIn('222222222', request.call_args.args[1])
            self.assertEqual(items[0]['category'], 'Sports Trading Cards')
            self.assertEqual(items[1]['category'], 'Computers:Mice')
            self.assertEqual(set(json.loads(cache.read_text())), {'111111111', '222222222'})
            with patch.object(sync, 'trading_call') as request:
                sync.enrich_categories(items, 'test-token', cache)
                request.assert_not_called()

    def test_stale_or_renamed_category_requires_refresh_and_failure_preserves_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory) / 'categories.json'
            for title, checked in [('Card', time.time() - 86401), ('Old title', time.time())]:
                before = json.dumps({'111111111': {'title': title, 'category': 'Old category', 'checkedAt': checked}})
                cache.write_text(before)
                reply = ET.fromstring(f'<GetItemResponse xmlns="{sync.NS["e"]}"/>')
                with patch.object(sync, 'trading_call', return_value=reply) as request:
                    with self.assertRaises(ValueError):
                        sync.enrich_categories([{'id': '111111111', 'title': 'Card'}], 'test-token', cache)
                    request.assert_called_once()
                self.assertEqual(cache.read_text(), before)


if __name__ == '__main__':
    unittest.main()
