"""Registry ticks and ties: every command has a handler, a known process, and the noun.verb grammar."""
import json
import re

from phmcp import registry
from phmcp.cli import main
from phmcp.portal import parse_rows


def test_every_command_resolves():
    proc_ids = {p["id"] for p in registry.processes()["processes"]}
    for cmd in registry.commands():
        assert re.fullmatch(r"[a-z]+\.[a-z]+", cmd["name"]), cmd["name"]
        assert cmd["process"] in proc_ids, cmd["process"]
        assert callable(registry.handler(cmd))


def test_every_process_in_a_trace():
    reg = registry.processes()
    traced = {pid for t in reg["traces"] for pid in t["processes"]}
    assert {p["id"] for p in reg["processes"]} <= traced


def test_mcp_tools_match_registry():
    from phmcp.server import build

    srv = build()
    names = {t.name for t in srv._tool_manager.list_tools()}
    assert names == {registry.tool_name(c) for c in registry.commands()}


def test_row_regex():
    rows = parse_rows("My Invoices\nJan 5, 2026 - Invoice #1000001\nDec 9, 2026 - Invoice #1000009\n")
    assert [r.invoice_id for r in rows] == ["1000009", "1000001"]
    assert rows[0].date == "2026-12-09"


def test_cli_parse_json_and_exit_codes(fixtures, capsys):
    assert main(["invoices", "parse", str(fixtures["golden"]), "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["total_due"] == 300.0 and out["checks"]["line_items_tie"]
    assert main(["invoices", "parse", str(fixtures["record"])]) == 1  # user error
    assert main(["invoices", "parse", str(fixtures["broken"])]) == 2  # failed rule check
