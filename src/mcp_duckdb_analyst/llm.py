"""LLM client abstractions for free-tier Gemini and Groq."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Any, Protocol


class LLMError(RuntimeError):
    """Raised when an LLM provider call fails or is misconfigured."""


class LLMClient(Protocol):
    """Protocol for text/SQL generation and result summarization."""

    def generate_sql(
        self,
        question: str,
        schema_context: str,
        error_context: str | None = None,
    ) -> str:
        """Generate a single read-only DuckDB SQL query for the question."""
        ...

    def summarize_results(
        self,
        question: str,
        sql: str,
        columns: list[str],
        rows: list[Any],
    ) -> str:
        """Summarize query results in plain English."""
        ...


def _strip_sql_fences(text: str) -> str:
    """Extract raw SQL from markdown code fences if present."""
    cleaned = text.strip()
    match = re.search(r"```(?:sql)?\s*(.*?)```", cleaned, re.IGNORECASE | re.DOTALL)
    if match:
        cleaned = match.group(1).strip()
    return cleaned.rstrip(";").strip() + ";"


def _build_sql_prompt(
    question: str,
    schema_context: str,
    error_context: str | None = None,
) -> str:
    prompt = (
        "You are an expert DuckDB SQL data analyst.\n"
        "Given the database schema below, write ONE valid, read-only DuckDB SQL query "
        "(SELECT, WITH, DESCRIBE, or SHOW only) that answers the user's question.\n"
        "Return ONLY the SQL query, with no explanation or markdown.\n\n"
        f"Schema:\n{schema_context}\n\n"
        f"Question: {question}\n"
    )
    if error_context:
        prompt += (
            f"\nThe previous SQL attempt failed with this error:\n{error_context}\n"
            "Fix the SQL query and return ONLY the corrected SQL.\n"
        )
    return prompt


def _build_summary_prompt(
    question: str,
    sql: str,
    columns: list[str],
    rows: list[Any],
) -> str:
    preview_rows = rows[:25]
    return (
        "You are a concise data analyst. Answer the user's question based on the SQL query "
        "and its returned rows. Mention key numbers clearly.\n\n"
        f"Question: {question}\n"
        f"SQL: {sql}\n"
        f"Columns: {columns}\n"
        f"Rows (up to 25): {preview_rows}\n"
    )


@dataclass
class GeminiClient:
    """Free-tier Gemini client using google-genai (default: gemini-3.8-flash)."""

    api_key: str
    model: str = "gemini-3.8-flash"

    def _generate(self, prompt: str) -> str:
        try:
            from google import genai  # type: ignore
        except ImportError as exc:
            raise LLMError(
                "google-genai is not installed. Run: pip install google-genai"
            ) from exc

        client = genai.Client(api_key=self.api_key)
        response = client.models.generate_content(
            model=self.model,
            contents=prompt,
        )
        text = getattr(response, "text", None)
        if not text:
            raise LLMError("Gemini returned an empty response.")
        return text.strip()

    def generate_sql(
        self,
        question: str,
        schema_context: str,
        error_context: str | None = None,
    ) -> str:
        raw = self._generate(_build_sql_prompt(question, schema_context, error_context))
        return _strip_sql_fences(raw)

    def summarize_results(
        self,
        question: str,
        sql: str,
        columns: list[str],
        rows: list[Any],
    ) -> str:
        return self._generate(_build_summary_prompt(question, sql, columns, rows))


@dataclass
class GroqClient:
    """Free-tier Groq client (default: llama-3.3-70b-versatile)."""

    api_key: str
    model: str = "llama-3.3-70b-versatile"

    def _generate(self, prompt: str) -> str:
        try:
            from groq import Groq  # type: ignore
        except ImportError as exc:
            raise LLMError("groq is not installed. Run: pip install groq") from exc

        client = Groq(api_key=self.api_key)
        completion = client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
        )
        content = completion.choices[0].message.content
        if not content:
            raise LLMError("Groq returned an empty response.")
        return content.strip()

    def generate_sql(
        self,
        question: str,
        schema_context: str,
        error_context: str | None = None,
    ) -> str:
        raw = self._generate(_build_sql_prompt(question, schema_context, error_context))
        return _strip_sql_fences(raw)

    def summarize_results(
        self,
        question: str,
        sql: str,
        columns: list[str],
        rows: list[Any],
    ) -> str:
        return self._generate(_build_summary_prompt(question, sql, columns, rows))


def create_llm_client(provider: str | None = None) -> LLMClient:
    """Create a Gemini or Groq LLM client from explicit provider or environment."""
    chosen = (provider or os.getenv("LLM_PROVIDER") or "").strip().lower()

    gemini_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    groq_key = os.getenv("GROQ_API_KEY")

    if not chosen:
        if gemini_key:
            chosen = "gemini"
        elif groq_key:
            chosen = "groq"
        else:
            raise LLMError(
                "No LLM API key found. Set GEMINI_API_KEY (free tier) or GROQ_API_KEY."
            )

    if chosen == "gemini":
        if not gemini_key:
            raise LLMError("GEMINI_API_KEY (or GOOGLE_API_KEY) is required for gemini.")
        model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
        return GeminiClient(api_key=gemini_key, model=model)

    if chosen == "groq":
        if not groq_key:
            raise LLMError("GROQ_API_KEY is required for groq.")
        model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        return GroqClient(api_key=groq_key, model=model)

    raise LLMError(f"Unsupported LLM provider: {chosen!r}. Use 'gemini' or 'groq'.")
