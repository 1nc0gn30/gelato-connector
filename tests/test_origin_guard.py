"""Only exact-port loopback pages may call this server from a browser (CSRF / port-suffix guard)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src")))
from gelato_connector.server import _is_local_origin, _is_valid_host


class TestOriginAndHostGuard(unittest.TestCase):
    def test_allowed_exact_port_origins(self):
        for o in (
            None,
            "",
            "http://127.0.0.1:8116",
            "http://localhost:8116",
            "http://[::1]:8116",
            "http://127.0.0.1:3000",
            "http://localhost:3000",
        ):
            self.assertTrue(_is_local_origin(o, server_port=8116), o)

    def test_blocked_origins_and_port_suffix_bypass(self):
        for o in (
            "http://127.0.0.1:81160",
            "http://localhost:9999",
            "https://127.0.0.1:8116",
            "https://evil.example",
            "null",
            "http://127.0.0.1.evil.com:8116",
            "file://",
            "chrome-extension://abc",
        ):
            self.assertFalse(_is_local_origin(o, server_port=8116), o)

    def test_host_header_validation(self):
        for h in ("127.0.0.1:8116", "localhost:8116", "[::1]:8116", "127.0.0.1", "localhost"):
            self.assertTrue(_is_valid_host(h, server_port=8116), h)
        for bad in ("evil.example.invalid", "evil.example:8116", "127.0.0.1:81160", "192.168.1.5:8116"):
            self.assertFalse(_is_valid_host(bad, server_port=8116), bad)


if __name__ == "__main__":
    unittest.main()
