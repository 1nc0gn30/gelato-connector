<p align="center">
  <img src="assets/hero-banner.svg" alt="Gelato Connector v2.7.0: Gelato Product v3 & Order v4 API client, 10-hub local shipping engine, FX-safe margin calculator, 300-DPI bleed auditor, and 6-tool MCP server" width="100%" />
</p>

<div align="center">

# Gelato Connector (`v2.7.0`)

Zero-dependency Python 3.10+ toolkit and loopback browser workstation for Gelato print-on-demand operations.

[![version](https://img.shields.io/badge/version-2.7.0-informational?style=flat-square)](package.json)
[![license](https://img.shields.io/badge/license-MIT-green?style=flat-square)](LICENSE)
[![python](https://img.shields.io/badge/python-3.10%2B-blue?style=flat-square)](pyproject.toml)
[![deps](https://img.shields.io/badge/deps-zero-lightgrey?style=flat-square)](src/gelato_connector/__init__.py)

</div>

| Products | Hubs | MCP tools | Workstation |
| :---: | :---: | :---: | :--- |
| 7 with Order v4 `product_uid` | 10 local (`US, CA, UK/GB, DE, FR, IT, ES, NL, AU, JP`) | 6 over stdio JSON-RPC 2.0 | `http://127.0.0.1:8116` |

- Zoth Studio route: `https://zoth.nullai.tech/tools/gelato-connector` (`http://127.0.0.1:3000/tools/gelato-connector`)
- Runtime dependencies: none (100% Python Standard Library)
- License: MIT

## 30-Second Quickstart

```bash
git clone https://github.com/1nc0gn30/gelato-connector.git
cd gelato-connector
python3 server.py --host 127.0.0.1 --port 8116
# http://127.0.0.1:8116 — workstation (Ivory Light / Obsidian Dark, zero CDN egress)
# or via CLI:
gelato-connector serve --host 127.0.0.1 --port 8116
# or via ZothOS user systemd service:
systemctl --user status gelato-connector.service
```

```bash
gelato-connector status --json
gelato-connector shipping --product wooden_framed_canvas_16x24 --country JP
gelato-connector margins --product wooden_framed_canvas_16x24 --price 68 --currency USD --country JP
```

## What It Does

- **Bundled Catalog (`catalog.py`)**: 7 print products (`acrylic_print_16x24`, `aluminum_print_16x24`, `wooden_framed_canvas_16x24`, `stanley_stella_organic_tee`, `ceramic_mug_15oz`, `enamel_campfire_mug`, `hardcover_photo_journal`) with Gelato Order API v4 `product_uid` strings, USD/EUR/GBP base costs, weights, and 300-DPI print specs.
- **10-Hub Local Shipping Engine (`shipping_engine.py`)**: Quotes local production rates, carriers, lead times, and FX-converted cross-border freight savings across 10 hub countries (`US`, `CA`, `UK`/`GB`, `DE`, `FR`, `IT`, `ES`, `NL`, `AU`, `JP`). Non-hub or non-local routes fall back to cross-border USD transit quotes with customs notices.
- **FX-Safe Multi-Currency Margin Engine (`margin_engine.py`)**: Converts destination hub shipping costs (such as `650 JPY` -> `$4.33 USD`) into the calculation currency (`USD`, `EUR`, `GBP`, `CAD`, `AUD`, `JPY`) before computing COGS, channel fees (Etsy `9.5% + $0.45`, Shopify & Direct Stripe `2.9% + $0.30`), net profit, margin %, break-even price, and recommended pricing tiers.
- **300-DPI Artwork & Bleed Auditor (`artwork_auditor.py`)**: Validates positive pixel dimensions (`width > 0`, `height > 0`), effective DPI, aspect ratio, and perimeter bleed compliance (marking `0 mm` bleed DTG apparel like `stanley_stella_organic_tee` as compliant).
- **Order API v4 Payload Builder & SSRF Guard (`client.py`)**: Builds schema-valid payloads for `POST https://order.gelatoapis.com/v4/orders` with safe `"orderType": "draft"` default, Gelato v4 `productUid`, and `validate_public_https_url()` blocking `file://`, `http://`, `localhost`, loopback, RFC1918 private, and `169.254.169.254` IMDS URLs.
- **Live Key Verification (`client.py`)**: When `GELATO_API_KEY` is exported, verifies against `GET https://product.gelatoapis.com/v3/catalogs`. Without a key, reports `api_connected: false` and `mode: "OFFLINE"`.

Catalog costs, reference FX rates, hub lead times, and shipping fees are bundled planning figures. Confirm live figures in your Gelato dashboard before publishing retail prices.

## How It Works

```mermaid
flowchart LR
    CLI["gelato-connector CLI / bin/gelato-connector-tui"] --> SRV["server.py :8116 loopback HTTP"]
    SRV --> CAT["catalog.py — 7 products"]
    SRV --> SHP["shipping_engine.py — 10 hubs"]
    SRV --> MRG["margin_engine.py — FX-safe margins"]
    SRV --> ADT["artwork_auditor.py — 300-DPI + bleed"]
    SRV --> PAY["client.py — draft payload + SSRF guard"]
    MCP["mcp_server.py — 6 tools over stdio"] --> CAT
    MCP --> SHP
    MCP --> MRG
    PAY -->|"POST /v4/orders"| GELATO[("Gelato Order v4")]
    PAY -->|"GET /v3/catalogs"| PROD[("Gelato Product v3")]
```

<details>
<summary>Repository tree</summary>

```text
src/gelato_connector/
├── catalog.py          # 7 bundled products with Gelato Order v4 product_uid + slug lookup
├── shipping_engine.py  # 10-hub LOCAL_HUBS table, UK/GB normalization, FX_TO_USD conversion
├── margin_engine.py    # FX-safe per-channel fees, net profit, break-even, price tiers
├── artwork_auditor.py  # Positive-dimension 300-DPI, aspect ratio, and DTG-aware bleed checks
├── client.py           # Product v3 & Order v4 client + validate_public_https_url SSRF guard
├── mcp_server.py       # JSON-RPC 2.0 stdio MCP server (6 tools)
├── server.py           # Loopback HTTP API + dual-theme workstation from public/
└── cli.py              # `gelato-connector` CLI (status, desktop, serve, mcp, catalog, shipping, margins, audit)
bin/gelato-connector       # Portable CLI launcher (ZOTH_REPO_DIR -> checkout -> /opt/gelato-connector)
bin/gelato-connector-tui   # Margin/shipping benchmark + live :8116 status probe (--status, --once, --json)
public/                    # Ivory Light + Obsidian Dark workstation (zero CDN egress)
```

</details>

### Security Controls (`127.0.0.1:8116`)

- Loopback-only `Host` header allowlist (`403 Forbidden` on DNS-rebinding hosts).
- Exact-port loopback `Origin` allowlist (`:8116` and Studio `:3000`; `403 Forbidden` on spoofed port suffixes like `:81160` and external origins across `GET`, `HEAD`, `OPTIONS`, `POST`, always emitting `Vary: Origin`, never `*`).
- All 4 HTTP security headers (`X-Frame-Options: SAMEORIGIN`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Content-Security-Policy` with loopback `frame-ancestors`).
- Static directory listing disabled (`GET /assets/` -> `403 Forbidden` JSON), `HEAD` supported on `/health` & `/api/*`, `1 MiB` request body cap (`413`), and strict JSON/numeric/dimension validation (`400`).

## CLI & API

| Area | Command / Route | Notes |
| :--- | :--- | :--- |
| CLI | `gelato-connector --version` | Print version (`2.7.0`) |
| CLI | `gelato-connector status --json` | Daemon status + counts (products, hubs, tools) |
| CLI | `gelato-connector --status` | Top-level status flag |
| CLI | `gelato-connector desktop --dry-run --json` | Workstation URL without opening a browser |
| CLI | `gelato-connector catalog [--category X]` | List the 7 products |
| CLI | `gelato-connector shipping --product … --country JP [--express]` | Local or cross-border quote |
| CLI | `gelato-connector margins --product … --price 68 --currency USD --country JP` | FX-safe multi-channel margins |
| CLI | `gelato-connector audit --product … --width 4000 --height 4800` | 300-DPI & bleed audit |
| CLI | `gelato-connector mcp` | Model Context Protocol stdio server (6 tools) |
| CLI | `gelato-connector-tui --status --json` | Daemon probe + engine summary |
| CLI | `gelato-connector-tui --once --json` | One benchmark pass (10 hubs × margins + shipping) |
| `GET`/`HEAD` | `/health`, `/api/health` | Status, `v2.7.0`, bound port, `apiConfigured` |
| `GET`/`HEAD` | `/api/stats` | Product count (`7`), hub count (`10`), currencies, MCP tool count (`6`) |
| `GET`/`HEAD` | `/api/products`, `/api/products/<id>` | Catalog list and single-item lookup |
| `GET`/`HEAD` | `/api/hubs` | 10 hubs + `FX_TO_USD` reference table |
| `GET`/`HEAD` | `/api/mcp/tools` | Machine-readable list of all 6 MCP tools |
| `GET` | `/api/shop` | Live key check or offline mode status |
| `POST` | `/api/margins` | FX-safe multi-channel margin calculation |
| `POST` | `/api/shipping` | Domestic/cross-border quote & freight savings |
| `POST` | `/api/compare-hubs` | Side-by-side hub quote comparison |
| `POST` | `/api/audit` | 300-DPI & bleed specification audit |
| `POST` | `/api/create-payload` | `draft` Order v4 JSON builder with SSRF URL guard |

### MCP Tools (`gelato-connector mcp` / `GET /api/mcp/tools`)

The Model Context Protocol server exposes 6 tools over stdio JSON-RPC 2.0:

| Tool | Description |
| :--- | :--- |
| `gelato_search_catalog` | Search the 7 products and Order v4 `product_uid`s |
| `gelato_get_shipping_quote` | Quote domestic or cross-border shipping with FX-converted freight savings |
| `gelato_calculate_margins` | Compute FX-safe COGS, channel fees, net profit, and break-even price |
| `gelato_audit_print_spec` | Audit pixel dimensions, effective DPI, aspect ratio, and bleed compliance |
| `gelato_create_order_payload` | Build `draft` Order API v4 JSON with public `https://` SSRF guard |
| `gelato_get_shop_info` | Verify `GELATO_API_KEY` against `/v3/catalogs` or report offline mode |

## Testing

```bash
PYTHONPATH=src /opt/zothos-ai-env/bin/pytest -q
```

## Support

Gelato Connector is free and open-access under the MIT license.

- **Stripe**: [Buy Us a Coffee](https://buy.stripe.com/3cIfZg27PdKo2D64Ocfw40X)
- **Solana Tip**: `GG2eQbVh8ut1BK6j1A2tz7pSySdLpD38BgyEhGcxdXoK`

## License

MIT License — Engineered by Neal Frazier Tech ([@1nc0gn30](https://github.com/1nc0gn30)) • [NullAI Platform](https://nullai.tech).
