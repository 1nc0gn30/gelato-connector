"""Unit tests for Gelato Connector v2.7.0.

100% Python Standard Library — Zero External Dependencies.
Engineered by Neal Frazier Tech (@1nc0gn30) • NullAI Platform.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src")))

from gelato_connector.artwork_auditor import audit_artwork, audit_artwork_dimensions
from gelato_connector.catalog import GELATO_PRODUCTS, get_product, search_catalog
from gelato_connector.client import GelatoClient, validate_public_https_url
from gelato_connector.margin_engine import calculate_margins, calculate_multi_channel_margins
from gelato_connector.mcp_server import TOOLS, handle_tool_call
from gelato_connector.shipping_engine import LOCAL_HUBS, compare_hub_quotes, convert_currency, get_shipping_quote


class TestGelatoCatalog(unittest.TestCase):
    def test_products_exist_with_v4_uids(self):
        self.assertEqual(len(GELATO_PRODUCTS), 7)
        for p in GELATO_PRODUCTS:
            self.assertIn("product_uid", p)
            self.assertFalse(p["product_uid"].startswith("gelato_"), p["product_uid"])

    def test_get_product_by_id_and_slug(self):
        p1 = get_product("acrylic_print_16x24")
        self.assertIsNotNone(p1)
        self.assertEqual(p1["category"], "Wall Art / Acrylic")

        p_slug = get_product("acrylic")
        self.assertIsNotNone(p_slug)
        self.assertEqual(p_slug["id"], "acrylic_print_16x24")

        p_tee = get_product("organic_tee")
        self.assertIsNotNone(p_tee)
        self.assertIn("DE", p_tee["local_production_countries"])

    def test_search_catalog(self):
        canvases = search_catalog(query="canvas")
        self.assertTrue(any(p["id"] == "wooden_framed_canvas_16x24" for p in canvases))


class TestGelatoShipping(unittest.TestCase):
    def test_domestic_us_shipping(self):
        quote = get_shipping_quote("acrylic_print_16x24", "US")
        self.assertTrue(quote["is_local_production"])
        self.assertEqual(quote["currency"], "USD")
        self.assertFalse(quote["duties_expected"])

    def test_domestic_germany_shipping(self):
        quote = get_shipping_quote("acrylic_print_16x24", "DE")
        self.assertTrue(quote["is_local_production"])
        self.assertEqual(quote["currency"], "EUR")
        self.assertGreater(quote["environmental_impact"]["carbon_reduction_pct"], 50.0)

    def test_gb_aliases_uk_hub(self):
        quote = get_shipping_quote("acrylic_print_16x24", "GB")
        self.assertTrue(quote["is_local_production"])
        self.assertEqual(quote["currency"], "GBP")
        self.assertEqual(quote["destination_iso2"], "GB")

    def test_jp_shipping_positive_jpy_savings(self):
        quote = get_shipping_quote("wooden_framed_canvas_16x24", "JP")
        self.assertTrue(quote["is_local_production"])
        self.assertEqual(quote["currency"], "JPY")
        self.assertEqual(quote["shipping_cost"], 650.0)
        self.assertGreater(quote["freight_savings_vs_cross_border"], 1000.0)
        self.assertAlmostEqual(quote["shipping_cost_usd"], 4.33, places=2)

    def test_cross_border_no_duplicate_regional_typo(self):
        quote = get_shipping_quote("acrylic_print_16x24", "ZZ")
        self.assertFalse(quote["is_local_production"])
        self.assertNotIn("Regional Regional", quote["production_hub"])

    def test_compare_hubs_ranks_all_ten_by_usd_cost(self):
        table = compare_hub_quotes("acrylic_print_16x24", 1, False)
        self.assertEqual(table["count"], 10)
        self.assertEqual(len(table["rows"]), 10)
        usds = [r["shipping_cost_usd"] for r in table["rows"]]
        self.assertEqual(usds, sorted(usds))
        self.assertEqual(table["best_hub"], table["rows"][0]["hub"])
        by_code = {r["hub"]: r for r in table["rows"]}
        self.assertTrue(by_code["US"]["is_local_production"])
        for code, row in by_code.items():
            if row["is_local_production"]:
                from gelato_connector.shipping_engine import LOCAL_HUBS as _HUBS
                self.assertEqual(row["currency"], _HUBS[code]["currency"])
            else:
                self.assertEqual(row["currency"], "USD")

    def test_compare_hubs_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            compare_hub_quotes("acrylic_print_16x24", 0)
        with self.assertRaises(ValueError):
            compare_hub_quotes("no-such-product", 1)
        with self.assertRaises(ValueError):
            compare_hub_quotes("acrylic_print_16x24", True)


class TestGelatoMargins(unittest.TestCase):
    def test_margins_usd(self):
        res = calculate_margins("acrylic_print_16x24", 68.00, currency="USD", channel="etsy")
        self.assertEqual(res["base_production_cost"], 29.50)
        self.assertGreater(res["net_profit"], 25.00)
        self.assertGreater(res["profit_margin_pct"], 35.0)

    def test_margins_eur(self):
        res = calculate_margins("acrylic_print_16x24", 65.00, currency="EUR", channel="shopify", destination_country="DE")
        self.assertEqual(res["currency"], "EUR")
        self.assertEqual(res["base_production_cost"], 27.20)
        self.assertGreater(res["net_profit"], 30.00)

    def test_margins_usd_to_jp_fx_converted(self):
        res = calculate_margins(
            "wooden_framed_canvas_16x24",
            68.00,
            currency="USD",
            channel="etsy",
            destination_country="JP",
        )
        self.assertEqual(res["currency"], "USD")
        self.assertEqual(res["shipping_currency_native"], "JPY")
        self.assertEqual(res["shipping_cost_native"], 650.0)
        self.assertAlmostEqual(res["shipping_cost"], 4.33, places=2)
        self.assertAlmostEqual(res["total_cogs"], 28.53, places=2)
        self.assertGreater(res["net_profit"], 30.0)
        self.assertGreater(res["profit_margin_pct"], 40.0)
        self.assertLess(res["break_even_price"], 40.0)

    def test_multi_channel_margins(self):
        res = calculate_multi_channel_margins("stanley_stella_organic_tee", 34.00, currency="USD")
        self.assertIn("etsy", res["channels"])
        self.assertIn("shopify", res["channels"])
        self.assertIn("direct", res["channels"])
        self.assertEqual(
            res["channels"]["shopify"]["platform_fees"],
            res["channels"]["direct"]["platform_fees"],
        )

    def test_currency_conversion_helper(self):
        self.assertAlmostEqual(convert_currency(650.0, "JPY", "USD"), 4.33, places=2)


class TestGelatoArtworkAuditor(unittest.TestCase):
    def test_audit_high_res(self):
        res = audit_artwork_dimensions("acrylic_print_16x24", 4800, 7200)
        self.assertEqual(res["print_quality_grade"], "EXCELLENT")
        self.assertTrue(res["is_print_ready"])
        self.assertTrue(res["bleed_compliance"])
        self.assertGreaterEqual(res["effective_dpi"], 300)

    def test_audit_low_res(self):
        res = audit_artwork_dimensions("acrylic_print_16x24", 1000, 1000)
        self.assertEqual(res["print_quality_grade"], "CRITICAL_LOW_RES")
        self.assertFalse(res["is_print_ready"])

    def test_dtg_apparel_zero_bleed_is_compliant(self):
        res = audit_artwork("stanley_stella_organic_tee", 4000, 4800)
        self.assertTrue(res["bleed_compliance"])
        self.assertIn("No bleed required for DTG apparel", res["bleed_note"])

    def test_zero_dimension_raises_value_error(self):
        with self.assertRaises(ValueError):
            audit_artwork("acrylic_print_16x24", 4800, 0)
        with self.assertRaises(ValueError):
            audit_artwork("acrylic_print_16x24", 0, 7200)


class TestGelatoClientAndMCP(unittest.TestCase):
    def test_ssrf_url_guard(self):
        self.assertEqual(validate_public_https_url("https://example.com/art.png"), "https://example.com/art.png")
        for bad in (
            "file:///etc/passwd",
            "http://example.com/art.png",
            "https://127.0.0.1/art.png",
            "https://localhost/art.png",
            "http://169.254.169.254/latest/meta-data/",
            "https://169.254.169.254/latest/meta-data/",
            "https://10.0.0.1/art.png",
            "https://192.168.1.10/art.png",
            "https://172.16.0.5/art.png",
            "https://[::1]/art.png",
            "https://intranet/art.png",
        ):
            with self.assertRaises(ValueError, msg=f"Expected rejection for {bad}"):
                validate_public_https_url(bad)

    def test_client_offline_and_safe_draft_payload(self):
        client = GelatoClient(api_key="")
        info = client.get_shop_info()
        self.assertEqual(info["mode"], "OFFLINE")
        self.assertFalse(info["api_connected"])
        self.assertIn("GELATO_API_KEY", info["error"])

        payload = client.create_order_payload("acrylic_print_16x24", "https://example.com/art.png")
        self.assertEqual(payload["orderType"], "draft")
        self.assertIn("shippingAddress", payload)
        uid = payload["items"][0]["productUid"]
        self.assertFalse(uid.startswith("gelato_"))
        self.assertIn("acrylic_print", uid)

    def test_mcp_tools_and_ssrf_block(self):
        self.assertEqual(len(TOOLS), 6)
        res = handle_tool_call("gelato_search_catalog", {"query": "aluminum"})
        self.assertIn("products", res)
        with self.assertRaises(ValueError):
            handle_tool_call(
                "gelato_create_order_payload",
                {"product_id": "acrylic_print_16x24", "image_url": "file:///etc/passwd"},
            )


if __name__ == "__main__":
    unittest.main()
