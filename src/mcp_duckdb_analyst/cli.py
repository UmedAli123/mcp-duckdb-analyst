"""CLI entrypoint for the Natural-Language SQL & Data Analyst Agent."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from mcp_duckdb_analyst import db
from mcp_duckdb_analyst.agent import AnalystAgent
from mcp_duckdb_analyst.llm import create_llm_client


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mcp-duckdb-analyst",
        description="Natural-language SQL & Data Analyst Agent powered by DuckDB + Gemini/Groq.",
    )
    parser.add_argument(
        "-q",
        "--question",
        help="Natural-language question to answer. Omit for interactive mode.",
    )
    parser.add_argument(
        "--data",
        default=None,
        help="Optional path to a CSV/Parquet/DuckDB file to load.",
    )
    parser.add_argument(
        "--provider",
        choices=["gemini", "groq"],
        default=None,
        help="LLM provider (defaults to auto-detect from env).",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=3,
        help="Maximum self-correcting SQL retry attempts (default: 3).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Output result as JSON.",
    )
    return parser


def _print_result(result, as_json: bool) -> None:
    if as_json:
        print(json.dumps(asdict(result), indent=2, default=str))
        return

    print(f"\nSQL ({result.attempts} attempt(s)):\n{result.sql}\n")
    if result.error:
        print(f"Error: {result.error}", file=sys.stderr)
        return
    print(f"Summary:\n{result.summary}\n")
    print(f"Rows returned: {result.row_count}")


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.data and hasattr(db, "load_data"):
        db.load_data(Path(args.data))

    llm = create_llm_client(provider=args.provider)
    agent = AnalystAgent(
        llm=llm,
        list_tables_fn=db.list_tables,
        describe_table_fn=db.describe_table,
        run_query_fn=db.run_readonly_query,
        max_retries=args.max_retries,
    )

    if args.question:
        result = agent.ask(args.question)
        _print_result(result, args.as_json)
        return 1 if result.error else 0

    print("Interactive DuckDB Analyst (type 'exit' or 'quit' to stop).")
    while True:
        try:
            question = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not question or question.lower() in {"exit", "quit"}:
            break
        result = agent.ask(question)
        _print_result(result, args.as_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
