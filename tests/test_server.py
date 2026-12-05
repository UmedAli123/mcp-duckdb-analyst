"""Unit tests for read-only SQL enforcement and DuckDB analytics queries."""

from __future__ import annotations

import pytest

from mcp_duckdb_analyst.db import DuckDBAnalyst, validate_readonly_query
from mcp_duckdb_analyst.server import describe_table, list_tables, run_readonly_query


class TestValidateReadonlyQuery:
    """Tests for read-only SQL enforcement."""

    @pytest.mark.parametrize(
        "sql",
        [
            "SELECT * FROM sample_sales",
            "  select count(*) from sample_sales  ",
            "WITH cte AS (SELECT * FROM sample_sales) SELECT * FROM cte",
            "DESCRIBE sample_sales",
            "-- comment\nSELECT region, SUM(total_amount) FROM sample_sales GROUP BY region",
            "/* block comment with DROP */ SELECT 1",
        ],
    )
    def test_allows_readonly_queries(self, sql: str) -> None:
        cleaned = validate_readonly_query(sql)
        assert cleaned == sql.strip()

    @pytest.mark.parametrize("sql", ["", "   ", "\n\t"])
    def test_rejects_empty_queries(self, sql: str) -> None:
        with pytest.raises(ValueError, match="must not be empty"):
            validate_readonly_query(sql)

    @pytest.mark.parametrize(
        "keyword,sql",
        [
            ("DROP", "DROP TABLE sample_sales"),
            ("DELETE", "delete from sample_sales where order_id = 1"),
            ("UPDATE", "UPDATE sample_sales SET quantity = 0"),
            ("INSERT", "INSERT INTO sample_sales VALUES (99, '2026-01-01', 'North', 'Tech', 'Mouse', 1, 10, 10)"),
            ("ALTER", "ALTER TABLE sample_sales ADD COLUMN note VARCHAR"),
            ("TRUNCATE", "TRUNCATE TABLE sample_sales"),
            ("CREATE", "CREATE TABLE evil (id INT)"),
            ("REPLACE", "REPLACE INTO sample_sales VALUES (1)"),
        ],
    )
    def test_rejects_mutating_keywords(self, keyword: str, sql: str) -> None:
        with pytest.raises(ValueError, match=keyword):
            validate_readonly_query(sql)


class TestDuckDBAnalyst:
    """Tests for DuckDBAnalyst against sample_sales.csv."""

    def test_list_tables_includes_sample_sales(self) -> None:
        analyst = DuckDBAnalyst()
        try:
            tables = analyst.list_tables()
            names = {t["name"] for t in tables}
            assert "sample_sales" in names
        finally:
            analyst.close()

    def test_describe_table_returns_columns(self) -> None:
        analyst = DuckDBAnalyst()
        try:
            schema = analyst.describe_table("sample_sales")
            col_names = {col["column_name"] for col in schema}
            assert {"order_id", "region", "category", "total_amount"}.issubset(col_names)
        finally:
            analyst.close()

    def test_describe_table_rejects_invalid_identifier(self) -> None:
        analyst = DuckDBAnalyst()
        try:
            with pytest.raises(ValueError, match="Invalid table name"):
                analyst.describe_table("sample_sales; DROP TABLE sample_sales")
        finally:
            analyst.close()

    def test_run_readonly_query_returns_results_and_respects_max_rows(self) -> None:
        analyst = DuckDBAnalyst()
        try:
            result = analyst.run_readonly_query(
                "SELECT order_id, region, total_amount FROM sample_sales ORDER BY order_id",
                max_rows=5,
            )
            assert result["columns"] == ["order_id", "region", "total_amount"]
            assert result["row_count"] == 5
            assert result["truncated"] is True
            assert len(result["rows"]) == 5
        finally:
            analyst.close()

    def test_run_readonly_query_rejects_invalid_max_rows(self) -> None:
        analyst = DuckDBAnalyst()
        try:
            with pytest.raises(ValueError, match="max_rows"):
                analyst.run_readonly_query("SELECT 1", max_rows=0)
        finally:
            analyst.close()

    def test_run_readonly_query_rejects_mutating_sql(self) -> None:
        analyst = DuckDBAnalyst()
        try:
            with pytest.raises(ValueError, match="DROP"):
                analyst.run_readonly_query("DROP VIEW sample_sales")
        finally:
            analyst.close()


class TestMCPServerTools:
    """Tests for FastMCP tool wrappers."""

    def test_server_tools_end_to_end(self) -> None:
        tables = list_tables()
        assert any(t["name"] == "sample_sales" for t in tables)

        schema = describe_table("sample_sales")
        assert len(schema) > 0

        res = run_readonly_query("SELECT COUNT(*) AS cnt FROM sample_sales")
        assert res["row_count"] == 1
        assert res["rows"][0]["cnt"] == 12
        assert res["truncated"] is False
