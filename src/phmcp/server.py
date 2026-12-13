"""stdio MCP server. Tools are generated from commands.yaml - same handlers as the CLI."""
from __future__ import annotations

from . import registry

try:
    from mcp.types import ToolAnnotations
except ImportError:  # very old mcp
    ToolAnnotations = None

# Human-readable titles. Every tool is read-only: nothing on the portal or on disk is changed.
TITLES = {
    "session_check": "Check portal session",
    "invoices_list": "List my invoices",
    "invoices_get": "Get an invoice",
    "invoices_parse": "Parse an invoice PDF",
    "pricing_lookup": "Look up a price",
}
OFFLINE = {"invoices_parse"}  # works on a local file only

try:  # mcp >= 2 renamed FastMCP -> MCPServer
    from mcp.server import MCPServer as _Server
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server


def build():
    srv = _Server("phmcp")
    for cmd in registry.commands():
        name = registry.tool_name(cmd)
        ann = None
        if ToolAnnotations is not None:
            ann = ToolAnnotations(title=TITLES.get(name, name), readOnlyHint=True, destructiveHint=False,
                                  idempotentHint=True, openWorldHint=name not in OFFLINE)
        srv.add_tool(registry.handler(cmd), name=name, title=TITLES.get(name, name),
                     description=cmd["description"], annotations=ann)
    return srv


def main() -> None:
    build().run()


if __name__ == "__main__":
    main()
