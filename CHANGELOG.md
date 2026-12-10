# Changelog

## Unreleased (2026-12-10)

### Added
- `phmcp pricing lookup <item> [--clinic <zip or name>] [--json]` and MCP tool `pricing_lookup` (process `MW.pricing.lookup`). Returns `{item, price_usd, source, as_of, clinic, reason, matches}`.
  - Reads the public vaccine page on passporthealthusa.com first and only trusts a dollar figure inside its "cost" section. The US site publishes none today.
  - Falls back to your own invoices: parses every PDF in `~/.phmcp/invoices` with `MW.invoice.parse` and returns the newest matching line's unit price, labelled `source: "your invoices"`.
  - Never invents a price. Unknown item → `price_usd: null` with a reason, exit 0. Empty item → exit 1. Public site unreachable and no invoices → exit 2.
- `tests/test_pricing.py`: golden, edge and must-refuse cases on synthetic invoices, plus an opt-in golden on your own real invoice (`PHMCP_REAL_INVOICE=…`, which asserts structure only).

### End-to-end run (synthetic data)
```
$ phmcp pricing lookup typhoid --json
{"item": "Typhoid (Typhim Vi)", "price_usd": 200.0, "source": "your invoices", ...}
$ phmcp pricing lookup "yellow fever"
yellow fever: no price - passporthealthusa.com publishes no price for this item; no line item matching 'yellow fever' in 1 invoice(s)
$ phmcp pricing lookup ""        # exit 1
```

## 0.1.0 (2026-12-07)
- `session check`, `invoices list`, `invoices get`, `invoices parse`, all read-only, plus the stdio MCP server.
