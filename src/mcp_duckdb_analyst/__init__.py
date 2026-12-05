"""$0-cost Python MCP server for read-only DuckDB analytics."""

from mcp_duckdb_analyst.db import DuckDBAnalyst, validate_readonly_query
from mcp_duckdb_analyst.server import main, mcp

__all__ = ["DuckDBAnalyst", "main", "mcp", "validate_readonly_query"]
__version__ = "0.1.0"
