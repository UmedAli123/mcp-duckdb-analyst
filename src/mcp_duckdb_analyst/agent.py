"""Natural-language SQL & Data Analyst Agent with self-correcting retry loop."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from mcp_duckdb_analyst.llm import LLMClient


@dataclass
class AnalysisResult:
    """Structured result from an AnalystAgent run."""

    question: str
    sql: str
    columns: list[str] = field(default_factory=list)
    rows: list[Any] = field(default_factory=list)
    row_count: int = 0
    summary: str = ""
    attempts: int = 0
    error: str | None = None


class AnalystAgent:
    """Translates natural language into read-only DuckDB SQL with self-correction."""

    def __init__(
        self,
        llm: LLMClient,
        list_tables_fn: Callable[[], Any],
        describe_table_fn: Callable[[str], Any],
        run_query_fn: Callable[[str], Any],
        max_retries: int = 3,
    ) -> None:
        self.llm = llm
        self.list_tables_fn = list_tables_fn
        self.describe_table_fn = describe_table_fn
        self.run_query_fn = run_query_fn
        self.max_retries = max(1, max_retries)

    def _build_schema_context(self) -> str:
        """Inspect available tables and their schemas via the DB/MCP tools."""
        tables_raw = self.list_tables_fn()
        if isinstance(tables_raw, dict) and "tables" in tables_raw:
            tables = tables_raw["tables"]
        elif isinstance(tables_raw, list):
            tables = tables_raw
        else:
            tables = []

        if not tables:
            return "No tables found."

        parts: list[str] = []
        for table in tables:
            table_name = table if isinstance(table, str) else str(table)
            desc = self.describe_table_fn(table_name)
            parts.append(f"Table: {table_name}\n{desc}")
        return "\n\n".join(parts)

    def ask(self, question: str) -> AnalysisResult:
        """Answer a natural-language question using a self-correcting SQL loop."""
        schema_context = self._build_schema_context()
        last_error: str | None = None
        last_sql = ""

        for attempt in range(1, self.max_retries + 1):
            sql = self.llm.generate_sql(
                question=question,
                schema_context=schema_context,
                error_context=last_error,
            )
            last_sql = sql
            try:
                raw_result = self.run_query_fn(sql)
            except Exception as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                continue

            columns, rows = _normalize_query_result(raw_result)
            try:
                summary = self.llm.summarize_results(
                    question=question,
                    sql=sql,
                    columns=columns,
                    rows=rows,
                )
            except Exception as exc:
                summary = f"Query succeeded ({len(rows)} rows). Summary unavailable: {exc}"

            return AnalysisResult(
                question=question,
                sql=sql,
                columns=columns,
                rows=rows,
                row_count=len(rows),
                summary=summary,
                attempts=attempt,
                error=None,
            )

        return AnalysisResult(
            question=question,
            sql=last_sql,
            attempts=self.max_retries,
            error=last_error or "Query failed after maximum retries.",
        )


def _normalize_query_result(raw: Any) -> tuple[list[str], list[Any]]:
    """Normalize dict or tuple/list query outputs into (columns, rows)."""
    if isinstance(raw, dict):
        columns = list(raw.get("columns", []))
        rows = list(raw.get("rows", []))
        if not columns and rows and isinstance(rows[0], dict):
            columns = list(rows[0].keys())
        return columns, rows
    if isinstance(raw, list):
        if raw and isinstance(raw[0], dict):
            return list(raw[0].keys()), raw
        return [], raw
    return [], []
