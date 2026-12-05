"""Read-only DuckDB analytics engine."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import duckdb

FORBIDDEN_SQL_PATTERN = re.compile(
    r"\b(DROP|DELETE|UPDATE|INSERT|ALTER|TRUNCATE|CREATE|REPLACE)\b",
    re.IGNORECASE,
)
VALID_IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def validate_readonly_query(sql: str) -> str:
    """Validate that a SQL query is non-empty and free of mutating keywords."""
    cleaned = sql.strip()
    if not cleaned:
        raise ValueError("SQL query must not be empty.")

    # Strip single-line and block comments before checking for mutating keywords.
    without_comments = re.sub(r"--.*?$|/\*.*?\*/", " ", cleaned, flags=re.MULTILINE | re.DOTALL)
    match = FORBIDDEN_SQL_PATTERN.search(without_comments)
    if match:
        raise ValueError(f"Mutating SQL keyword '{match.group(1).upper()}' is not allowed.")

    return cleaned


class DuckDBAnalyst:
    """Wrapper around a DuckDB connection for safe read-only analytics."""

    def __init__(
        self,
        db_path: str = ":memory:",
        data_dir: str | Path | None = None,
    ) -> None:
        self.db_path = db_path
        is_memory = db_path == ":memory:"
        self.conn = duckdb.connect(database=db_path, read_only=not is_memory)

        if is_memory:
            resolved_data_dir = (
                Path(data_dir)
                if data_dir is not None
                else Path(__file__).resolve().parents[2] / "data"
            )
            if resolved_data_dir.is_dir():
                self._load_data_dir(resolved_data_dir)

    def _load_data_dir(self, data_dir: Path) -> None:
        """Register CSV and Parquet files in data_dir as DuckDB views."""
        for csv_file in sorted(data_dir.glob("*.csv")):
            view_name = re.sub(r"[^A-Za-z0-9_]", "_", csv_file.stem)
            if VALID_IDENTIFIER_PATTERN.match(view_name):
                escaped = str(csv_file).replace("'", "''")
                self.conn.execute(
                    f"CREATE OR REPLACE VIEW {view_name} AS SELECT * FROM read_csv_auto('{escaped}')"
                )

        for parquet_file in sorted(data_dir.glob("*.parquet")):
            view_name = re.sub(r"[^A-Za-z0-9_]", "_", parquet_file.stem)
            if VALID_IDENTIFIER_PATTERN.match(view_name):
                escaped = str(parquet_file).replace("'", "''")
                self.conn.execute(
                    f"CREATE OR REPLACE VIEW {view_name} AS SELECT * FROM read_parquet('{escaped}')"
                )

    def list_tables(self) -> list[dict[str, Any]]:
        """List available tables and views in the DuckDB database."""
        rows = self.conn.execute(
            """
            SELECT table_schema, table_name, table_type
            FROM information_schema.tables
            WHERE table_schema NOT IN ('information_schema', 'pg_catalog')
            ORDER BY table_schema, table_name
            """
        ).fetchall()
        return [
            {"schema": schema, "name": name, "type": table_type}
            for schema, name, table_type in rows
        ]

    def describe_table(self, table_name: str) -> list[dict[str, Any]]:
        """Return column names, types, and nullability for a table or view."""
        if not VALID_IDENTIFIER_PATTERN.match(table_name):
            raise ValueError(f"Invalid table name: {table_name!r}")

        cursor = self.conn.execute(f"DESCRIBE {table_name}")
        columns = [desc[0] for desc in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def run_readonly_query(self, sql: str, max_rows: int = 100) -> dict[str, Any]:
        """Execute a validated read-only SQL query and return bounded results."""
        cleaned = validate_readonly_query(sql)
        if max_rows < 1:
            raise ValueError("max_rows must be at least 1.")

        cursor = self.conn.execute(cleaned)
        columns = [desc[0] for desc in cursor.description] if cursor.description else []
        fetched = cursor.fetchmany(max_rows + 1)
        truncated = len(fetched) > max_rows
        rows = [dict(zip(columns, row)) for row in fetched[:max_rows]]

        return {
            "columns": columns,
            "rows": rows,
            "row_count": len(rows),
            "truncated": truncated,
        }

    def close(self) -> None:
        """Close the underlying DuckDB connection."""
        self.conn.close()
