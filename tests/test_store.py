import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import store


class StoreTests(unittest.IsolatedAsyncioTestCase):
    async def test_database_initialization_and_key_value_round_trip(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = str(Path(temp_dir) / "bot.db")
            with patch("app.store.settings.db_path", db_path):
                await store.init()
                await store.kv_set("test-key", "test-value")

                self.assertEqual(await store.kv_get("test-key"), "test-value")
