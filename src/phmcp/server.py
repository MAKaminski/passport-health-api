"""stdio MCP server. Tools are generated from commands.yaml - same handlers as the CLI."""
from __future__ import annotations

from . import registry

try:  # mcp >= 2 renamed FastMCP -> MCPServer
    from mcp.server import MCPServer as _Server
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server


def build():
    srv = _Server("phmcp")
    for cmd in registry.commands():
        srv.add_tool(registry.handler(cmd), name=registry.tool_name(cmd), description=cmd["description"])
    return srv


def main() -> None:
    build().run()


if __name__ == "__main__":
    main()
