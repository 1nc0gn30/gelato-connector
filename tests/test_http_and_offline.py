"""HTTP API (ephemeral port), security hardening, MCP protocol, CLI/TUI, and offline honesty tests."""
import http.client
import io
import json
import os
import subprocess
import sys
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from gelato_connector import __version__
from gelato_connector.cli import main as cli_main
from gelato_connector.client import GelatoClient
from gelato_connector.mcp_server import handle_request
from gelato_connector.server import GelatoHTTPServer, GelatoRequestHandler
from gelato_connector.shipping_engine import LOCAL_HUBS, get_shipping_quote


class TestOfflineClient(unittest.TestCase):
    def test_request_without_key_raises_clear_error(self):
        with mock.patch.dict(os.environ, {"GELATO_API_KEY": ""}):
            client = GelatoClient()
            with self.assertRaises(RuntimeError) as ctx:
                client._request("/catalogs")
        self.assertIn("GELATO_API_KEY is not set", str(ctx.exception))

    def test_shop_info_never_fakes_an_organization(self):
        with mock.patch.dict(os.environ, {"GELATO_API_KEY": ""}):
            info = GelatoClient().get_shop_info()
        self.assertFalse(info["api_connected"])
        self.assertNotIn("name", info)
        self.assertNotIn("plan", info)

    def test_order_payload_currency_by_country(self):
        c = GelatoClient(api_key="")
        self.assertEqual(c.create_order_payload("acrylic_print_16x24", "https://example.com/a.png", country="DE")["currency"], "EUR")
        self.assertEqual(c.create_order_payload("acrylic_print_16x24", "https://example.com/a.png", country="UK")["currency"], "GBP")
        self.assertEqual(c.create_order_payload("acrylic_print_16x24", "https://example.com/a.png", country="GB")["currency"], "GBP")
        self.assertEqual(c.create_order_payload("acrylic_print_16x24", "https://example.com/a.png", country="US")["currency"], "USD")
        with self.assertRaises(LookupError):
            c.create_order_payload("no_such_product", "https://example.com/a.png")


class TestShipping(unittest.TestCase):
    def test_express_costs_more_than_standard(self):
        std = get_shipping_quote("acrylic_print_16x24", "DE", False)
        exp = get_shipping_quote("acrylic_print_16x24", "DE", True)
        self.assertEqual(len(LOCAL_HUBS), 10)
        self.assertGreater(exp["shipping_cost"], std["shipping_cost"])


class TestHttpApiSecurityAndMath(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = GelatoHTTPServer(("127.0.0.1", 0), GelatoRequestHandler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _raw_req(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        hdrs = dict(headers or {})
        payload = None
        if body is not None:
            if isinstance(body, (bytes, bytearray)):
                payload = body
            elif isinstance(body, str):
                payload = body.encode("utf-8")
            else:
                payload = json.dumps(body).encode("utf-8")
                hdrs.setdefault("Content-Type", "application/json")
        try:
            conn.request(method, path, body=payload, headers=hdrs)
        except (BrokenPipeError, ConnectionResetError):
            pass
        resp = conn.getresponse()
        raw = resp.read()
        resp_headers = {k.lower(): v for k, v in resp.getheaders()}
        conn.close()
        return resp.status, resp_headers, raw

    def _assert_security_headers(self, hdrs):
        self.assertEqual(hdrs.get("x-frame-options"), "SAMEORIGIN")
        self.assertEqual(hdrs.get("x-content-type-options"), "nosniff")
        self.assertEqual(hdrs.get("referrer-policy"), "strict-origin-when-cross-origin")
        csp = hdrs.get("content-security-policy", "")
        self.assertIn("default-src 'self'", csp)
        self.assertIn("frame-ancestors 'self' http://127.0.0.1:* http://localhost:*", csp)
        self.assertEqual(hdrs.get("vary"), "Origin")
        self.assertNotEqual(hdrs.get("access-control-allow-origin"), "*")

    def test_health_headers_and_head_endpoints(self):
        status, hdrs, raw = self._raw_req("GET", "/health")
        self.assertEqual(status, 200)
        self._assert_security_headers(hdrs)
        data = json.loads(raw)
        self.assertEqual(data["port"], self.port)
        self.assertEqual(data["version"], __version__)

        for endpoint in ("/", "/health", "/api/health", "/api/stats", "/api/products", "/api/hubs", "/api/mcp/tools"):
            st, h, body = self._raw_req("HEAD", endpoint)
            self.assertEqual(st, 200, endpoint)
            self.assertEqual(body, b"", endpoint)
            self._assert_security_headers(h)

    def test_host_dns_rebinding_blocked(self):
        for method in ("GET", "HEAD", "OPTIONS", "POST"):
            st, hdrs, _ = self._raw_req(
                method,
                "/health",
                body={} if method == "POST" else None,
                headers={"Host": "evil.example.invalid"},
            )
            self.assertEqual(st, 403, method)
            self._assert_security_headers(hdrs)

    def test_origin_exact_port_and_port_suffix_blocked(self):
        valid_origin = f"http://127.0.0.1:{self.port}"
        st, hdrs, _ = self._raw_req("GET", "/health", headers={"Origin": valid_origin})
        self.assertEqual(st, 200)
        self.assertEqual(hdrs.get("access-control-allow-origin"), valid_origin)
        self._assert_security_headers(hdrs)

        studio_origin = "http://127.0.0.1:3000"
        st, hdrs, _ = self._raw_req("OPTIONS", "/api/margins", headers={"Origin": studio_origin})
        self.assertEqual(st, 204)
        self.assertEqual(hdrs.get("access-control-allow-origin"), studio_origin)

        for bad_origin in (f"http://127.0.0.1:{self.port}0", "https://evil.example"):
            for method in ("GET", "HEAD", "OPTIONS", "POST"):
                st, hdrs, _ = self._raw_req(
                    method,
                    "/api/margins" if method in ("OPTIONS", "POST") else "/health",
                    body={} if method == "POST" else None,
                    headers={"Origin": bad_origin},
                )
                self.assertEqual(st, 403, f"{method} {bad_origin}")
                self.assertNotIn("access-control-allow-origin", hdrs)
                self._assert_security_headers(hdrs)

    def test_directory_listing_disabled(self):
        st, hdrs, raw = self._raw_req("GET", "/assets/")
        self.assertEqual(st, 403)
        self._assert_security_headers(hdrs)
        self.assertIn("Directory listing", json.loads(raw)["error"])

    def test_body_cap_413(self):
        oversized = b'{"x":"' + (b"a" * (1024 * 1024 + 512)) + b'"}'
        st, hdrs, _ = self._raw_req("POST", "/api/margins", body=oversized, headers={"Content-Type": "application/json"})
        self.assertEqual(st, 413)
        self._assert_security_headers(hdrs)

    def test_malformed_and_invalid_inputs_return_400(self):
        cases = [
            ("/api/margins", "[1,2,3]"),
            ("/api/margins", {"productId": "acrylic_print_16x24", "retailPrice": "notanumber"}),
            ("/api/shipping", {"productId": "acrylic_print_16x24", "quantity": "bad"}),
            ("/api/audit", {"productId": "acrylic_print_16x24", "widthPx": 4800, "heightPx": 0}),
            ("/api/audit", {"productId": "acrylic_print_16x24", "widthPx": True, "heightPx": 7200}),
        ]
        for path, payload in cases:
            st, hdrs, _ = self._raw_req("POST", path, body=payload)
            self.assertEqual(st, 400, f"{path} {payload}")
            self._assert_security_headers(hdrs)

    def test_ssrf_blocked_and_valid_draft_payload_returned(self):
        for bad_url in ("file:///etc/passwd", "http://169.254.169.254/latest/meta-data/"):
            st, _, raw = self._raw_req(
                "POST",
                "/api/create-payload",
                body={"productId": "acrylic_print_16x24", "imageUrl": bad_url},
            )
            self.assertEqual(st, 400, bad_url)
            self.assertIn("error", json.loads(raw))

        st, _, raw = self._raw_req(
            "POST",
            "/api/create-payload",
            body={
                "productId": "acrylic_print_16x24",
                "imageUrl": "https://example.com/art.png",
                "artworkTitle": "Botanical Plate",
            },
        )
        self.assertEqual(st, 200)
        p = json.loads(raw)["gelato_order_payload"]
        self.assertEqual(p["orderType"], "draft")
        self.assertFalse(p["items"][0]["productUid"].startswith("gelato_"))
        self.assertEqual(p["items"][0]["title"], "Botanical Plate")

        st404, _, _ = self._raw_req("POST", "/api/create-payload", body={"productId": "nope"})
        self.assertEqual(st404, 404)

    def test_jp_fx_converted_margins_and_shipping_over_http(self):
        st, _, raw = self._raw_req(
            "POST",
            "/api/margins",
            body={
                "productId": "wooden_framed_canvas_16x24",
                "retailPrice": 68.0,
                "currency": "USD",
                "destinationCountry": "JP",
            },
        )
        self.assertEqual(st, 200)
        etsy = json.loads(raw)["margins"]["channels"]["etsy"]
        self.assertGreater(etsy["net_profit"], 30.0)
        self.assertGreater(etsy["profit_margin_pct"], 40.0)
        self.assertLess(etsy["total_cogs"], 35.0)

        st2, _, raw2 = self._raw_req(
            "POST",
            "/api/shipping",
            body={"productId": "wooden_framed_canvas_16x24", "destinationCountry": "JP"},
        )
        self.assertEqual(st2, 200)
        ship = json.loads(raw2)["shipping"]
        self.assertEqual(ship["currency"], "JPY")
        self.assertGreater(ship["freight_savings_vs_cross_border"], 1000.0)

    def test_api_mcp_tools_endpoint(self):
        st, _, raw = self._raw_req("GET", "/api/mcp/tools")
        self.assertEqual(st, 200)
        data = json.loads(raw)
        self.assertEqual(data["count"], 6)
        self.assertEqual(data["version"], __version__)


class TestCliTuiAndMcp(unittest.TestCase):
    def test_status_json_offline_and_desktop(self):
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {"GELATO_API_KEY": ""}), redirect_stdout(buf):
            rc = cli_main(["--port", "1", "--json"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["status"], "standby")
        self.assertEqual(data["version"], __version__)
        self.assertEqual(data["local_hubs"], len(LOCAL_HUBS))

        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            rc2 = cli_main(["desktop", "--dry-run", "--json"])
        self.assertEqual(rc2, 0)
        d2 = json.loads(buf2.getvalue())
        self.assertEqual(d2["service"], "gelato-connector")
        self.assertIn("127.0.0.1:8116", d2["url"])

    def test_bin_cli_and_tui_zero_home_leaks(self):
        cli_bin = str(REPO_ROOT / "bin" / "gelato-connector")
        tui_bin = str(REPO_ROOT / "bin" / "gelato-connector-tui")

        for cmd in (
            [sys.executable, cli_bin, "--status", "--json", "--port", "1"],
            [sys.executable, cli_bin, "desktop", "--dry-run", "--json"],
            [sys.executable, tui_bin, "--status", "--json", "--port", "1"],
            [sys.executable, tui_bin, "--once", "--json", "--iterations", "2", "--port", "1"],
        ):
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertNotIn("/home/", proc.stdout)
            parsed = json.loads(proc.stdout)
            self.assertEqual(parsed["version"], __version__)

    def test_mcp_initialize_and_ssrf_error(self):
        init = handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(init["result"]["serverInfo"]["name"], "gelato-connector")
        self.assertEqual(init["result"]["serverInfo"]["version"], __version__)
        self.assertIsNone(handle_request({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        bad = handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "nope"}})
        self.assertTrue(bad["result"]["isError"])
        ssrf = handle_request({
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "gelato_create_order_payload",
                "arguments": {"product_id": "acrylic_print_16x24", "image_url": "http://169.254.169.254/latest/meta-data/"},
            },
        })
        self.assertTrue(ssrf["result"]["isError"])


if __name__ == "__main__":
    unittest.main()
