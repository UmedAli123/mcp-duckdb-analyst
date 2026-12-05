# mcp-duckdb-analyst

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![DuckDB](https://img.shields.io/badge/engine-DuckDB-FFF000.svg)](https://duckdb.org/)
[![MCP](https://img.shields.io/badge/protocol-MCP-black.svg)](https://modelcontextprotocol.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

An **MCP (Model Context Protocol) server** and **autonomous SQL data analyst agent** powered by **DuckDB**. Point it at local CSV or Parquet datasets, ask questions in natural language, and let the agent inspect schemas, generate read-only SQL, recover from query errors, and return structured insights.

---

## Architecture

```mermaid
flowchart LR
    User["User / MCP Client (Claude, Cursor, CLI)"] --> Agent["Analyst Agent (Gemini / Groq)"]
    Agent --> Server["FastMCP Server (stdio)"]
    Server --> Guard["Read-Only SQL Guard"]
    Guard --> Engine["DuckDB In-Process Engine"]
    Engine --> Data[("data/*.csv, *.parquet")]
```

### Core Capabilities
- **Automatic Dataset Discovery:** Loads `.csv` and `.parquet` files from `data/` into DuckDB views on startup.
- **Read-Only SQL Guardrails:** `validate_readonly_query` enforces strict read-only execution and blocks mutating statements (`DROP`, `DELETE`, `UPDATE`, `INSERT`, `ALTER`, `TRUNCATE`, `CREATE`, `REPLACE`).
- **Self-Correcting SQL Loop:** When a generated query fails, the agent inspects the DuckDB error message, rewrites the SQL, and retries automatically.
- **Dual Interface:** Use it standalone via the **interactive CLI** or plug it directly into **Claude Desktop / Cursor** as an MCP server.

---

## MCP Tools Exposed

| Tool | Description |
| :--- | :--- |
| `list_tables` | Lists all available tables and views in the DuckDB instance. |
| `describe_table` | Returns column names and data types for a given table. |
| `run_readonly_query` | Validates and executes a read-only SQL query with row-limit protection. |

---

## Quickstart

### 1. Clone & Install

```bash
git clone https://github.com/<your-username>/mcp-duckdb-analyst.git
cd mcp-duckdb-analyst

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
cp .env.example .env
```

Add your `GEMINI_API_KEY` or `GROQ_API_KEY` to `.env`.

### 3. Run the Analyst CLI

```bash
# Interactive mode
PYTHONPATH=src python -m mcp_duckdb_analyst.cli

# One-shot question
PYTHONPATH=src python -m mcp_duckdb_analyst.cli "Which region had the highest total sales?"
```

### 4. Run the MCP Server (stdio)

```bash
PYTHONPATH=src python -m mcp_duckdb_analyst.server
```

---

## Connect to Claude Desktop / Cursor

Add the following to your MCP client configuration:

```json
{
  "mcpServers": {
    "duckdb-analyst": {
      "command": "/absolute/path/to/mcp-duckdb-analyst/.venv/bin/python",
      "args": ["-m", "mcp_duckdb_analyst.server"],
      "env": {
        "PYTHONPATH": "/absolute/path/to/mcp-duckdb-analyst/src"
      }
    }
  }
}
```

---

## Docker

```bash
docker build -t mcp-duckdb-analyst .
docker run --rm -i --env-file .env -v "$(pwd)/data:/app/data" mcp-duckdb-analyst
```

---

## Project Structure

```text
mcp-duckdb-analyst/
├── data/
│   └── sample_sales.csv          # Sample dataset for immediate testing
├── src/
│   └── mcp_duckdb_analyst/
│       ├── __init__.py
│       ├── db.py                 # DuckDB loader & read-only SQL validator
│       ├── server.py             # FastMCP server & tool definitions
│       ├── llm.py                # Gemini / Groq LLM client abstraction
│       ├── agent.py              # Self-correcting SQL analyst agent
│       └── cli.py                # Interactive & one-shot CLI
├── tests/
│   └── test_server.py            # Unit tests for SQL guard & MCP tools
├── Dockerfile
├── requirements.txt
└── .env.example
```

---

## Testing

```bash
PYTHONPATH=src pytest -v
```
