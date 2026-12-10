import unittest
from unittest.mock import patch
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from golem_free_federation import request_free_provider,ConsumptionError
import golem_ai_horde_anonymous as horde
from janus_genesis import TrinityNarrator,GenesisConfig,PlayerState,Intent
class Tests(unittest.TestCase):
    def test_golem_transport_closed(self):
        with patch("urllib.request.build_opener",side_effect=AssertionError("network")):
            with self.assertRaisesRegex(ConsumptionError,"KEY_GATEWAY_REQUIRED"):
                request_free_provider(None,"https://not-allowed.invalid","fixture",b"public")
    def test_horde_request_only(self):
        with patch("urllib.request.build_opener",side_effect=AssertionError("network")):
            d=horde.query_public(execute=True)
        self.assertEqual(d["attempts"],0);self.assertEqual(d["key_request"]["card_id"],"uncertainty")
    def test_legacy_narrator_has_no_direct_http(self):
        import inspect
        source=inspect.getsource(TrinityNarrator.generate)
        self.assertNotIn("urlopen",source);self.assertNotIn("api_key",source)
        self.assertIn("self._offline",source)
