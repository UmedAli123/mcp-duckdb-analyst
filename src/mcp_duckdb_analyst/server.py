"""FastMCP server exposing read-only DuckDB analytics tools."""

from __future__ import annotations

import os
from typing import Any

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:
    from mcp.server.fastmcp import FastMCP as MCPServer

from mcp_duckdb_analyst.db import DuckDBAnalyst

mcp = MCPServer("mcp-duckdb-analyst")
_analyst: DuckDBAnalyst | None = None


def get_analyst() -> DuckDBAnalyst:
    """Return a lazily initialized DuckDBAnalyst instance."""
    global _analyst
    if _analyst is None:
        db_path = os.environ.get("MCP_DUCKDB_PATH", ":memory:")
        data_dir = os.environ.get("MCP_DATA_DIR")
        _analyst = DuckDBAnalyst(db_path=db_path, data_dir=data_dir)
    return _analyst


@mcp.tool()
def list_tables() -> list[dict[str, Any]]:
    """List all tables and views available in the DuckDB analytics database."""
    return get_analyst().list_tables()


@mcp.tool()
def describe_table(table_name: str) -> list[dict[str, Any]]:
    """Describe the schema (columns and types) of a given table or view."""
    return get_analyst().describe_table(table_name)


@mcp.tool()
def run_readonly_query(sql: str, max_rows: int = 100) -> dict[str, Any]:
    """Run a read-only SQL query against DuckDB. Rejects DROP/DELETE/UPDATE/INSERT/ALTER."""
    return get_analyst().run_readonly_query(sql, max_rows=max_rows)


def main() -> None:
    """Run the MCP server over stdio."""
    mcp.run()


if __name__ == "__main__":
    main()
