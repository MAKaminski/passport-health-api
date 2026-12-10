"""phmcp <noun> <verb> [flags]  - generated from commands.yaml.

Data -> stdout, errors -> stderr. Exit codes: 0 ok, 1 user error, 2 system/upstream error.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys

from . import registry
from .models import PhmcpError


def _build() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="phmcp", description="Your Passport Health invoices, read-only.")
    nouns = p.add_subparsers(dest="noun", required=True)
    nouns.add_parser("serve", help="Run the stdio MCP server")
    by_noun: dict[str, argparse._SubParsersAction] = {}
    for cmd in registry.commands():
        noun, verb = cmd["name"].split(".")
        if noun not in by_noun:
            by_noun[noun] = nouns.add_parser(noun).add_subparsers(dest="verb", required=True)
        sp = by_noun[noun].add_parser(verb, help=cmd["description"], description=cmd["description"])
        sp.add_argument("--json", action="store_true", help=f"Print {cmd['returns']} as JSON")
        sp.set_defaults(_cmd=cmd)
        for a in cmd["args"]:
            if a["required"]:
                sp.add_argument(a["name"], help=a["help"])
            else:
                sp.add_argument(f"--{a['name']}", help=a["help"])
    return p


def _human(name: str, out) -> str:
    if name == "invoices.list":
        if not out:
            return "No invoices."
        rows = [f"{'ID':<12}{'DATE':<12}"] + [f"{r['invoice_id']:<12}{r['date']:<12}" for r in out]
        return "\n".join(rows) + f"\n{len(out)} invoice(s)"
    if name in ("invoices.get", "invoices.parse"):
        lines = [f"Invoice #{out['invoice_id']}  {out['date_of_service']}  paid {out['payment_method'] or '-'}"]
        lines.append(f"{'DESCRIPTION':<44}{'CPT':<7}{'ICD-10':<8}{'QTY':>5}{'TOTAL':>12}")
        for i in out["line_items"]:
            lines.append(f"{i['description'][:43]:<44}{i['cpt'] or '':<7}{i['icd10'] or '':<8}{i['qty']:>5g}{i['total']:>12,.2f}")
        c = out["checks"]
        lines.append(f"{'TOTAL DUE':<64}{out['total_due']:>12,.2f}")
        lines.append(f"check: line items tie to total (delta {c['delta']:+.2f}) {'OK' if c['line_items_tie'] else 'FAIL'}")
        if out.get("pdf_path"):
            lines.append(f"saved: {out['pdf_path']}")
        return "\n".join(lines)
    if name == "pricing.lookup":
        if out["price_usd"] is None:
            return f"{out['item']}: no price - {out['reason']}"
        head = f"{out['item']}: ${out['price_usd']:,.2f}  source: {out['source']}  as of {out['as_of']}"
        if out.get("clinic"):
            head += f"  clinic: {out['clinic']}"
        more = len(out.get("matches") or []) - 1
        return head + (f"\n(+{more} older match(es); --json for all)" if more > 0 else "")
    if name == "session.check":
        return "session: signed in" if out["ok"] else "session: signed OUT - sign in at https://mypassporthealth.com"
    return json.dumps(out, indent=2)


def main(argv: list[str] | None = None) -> int:
    args = _build().parse_args(argv)
    if args.noun == "serve":
        from .server import main as serve

        serve()
        return 0
    cmd = args._cmd
    kwargs = {a["name"]: getattr(args, a["name"]) for a in cmd["args"]}
    try:
        out = asyncio.run(registry.handler(cmd)(**kwargs))
    except PhmcpError as e:
        print(f"error: {e}", file=sys.stderr)
        return e.exit_code
    print(json.dumps(out, indent=2) if args.json else _human(cmd["name"], out))
    if cmd["name"] == "session.check" and not out["ok"]:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
