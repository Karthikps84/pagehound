"""Totals, averages and extremes over a whole spreadsheet. The model only says what to calculate (as JSON);
pandas does the arithmetic. No model-written code is ever run."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

from loaders.document_loader import STRUCTURED_EXTENSIONS, text_encoding
from utils.logger import get_logger

logger = get_logger("tabular")

_WANTS_CALCULATION = re.compile(
    r"\b(totals?|sum|average|avg|mean|median|highest|lowest|maximum|minimum|max|min|largest|smallest|biggest|"
    r"most|least|how many|how much|count|number of|top)\b", re.I,
)
_OPS = {"sum": "Total", "mean": "Average", "median": "Median", "min": "Lowest", "max": "Highest", "count": "Count"}
_COMPARE = {"==": "is", "!=": "is not", ">": "over", ">=": "at least", "<": "under", "<=": "at most",
            "contains": "contains"}
UNSUPPORTED = (
    "I can't calculate that reliably from the whole table. I can give totals, averages, medians, minimums, "
    "maximums and counts, with filters and grouping."
)

PROMPT = """You turn a question about spreadsheets into one JSON object. Reply with the JSON only.

Tables:
{tables}

Earlier questions:
{history}

Question: {question}

Format: {{"op": "sum|mean|median|min|max|count", "table": 0, "column": "name", "filters": [{{"column": "name", "op": "==|!=|>|>=|<|<=|contains", "value": "x"}}], "group_by": null}}
Use "group_by" for questions like "which region has the highest total" or "which region sold the most"
(op "sum" of the money or quantity column, grouped by region).
Reply {{"op": "none"}} if the question is not about these tables.
Reply {{"op": "unsupported"}} if it needs a calculation this format cannot express, such as a ratio or a growth rate."""


def wants_calculation(question: str) -> bool:
    return bool(_WANTS_CALCULATION.search(question or ""))


# shortcut: a "Total" row inside the sheet is counted as data; detect summary rows if that shows up
def load_tables(paths: list[Path]) -> list[tuple[str, pd.DataFrame]]:
    tables = []
    for path in paths:
        if path.suffix.lower() not in STRUCTURED_EXTENSIONS:
            continue
        try:
            if path.suffix.lower() == ".csv":
                sheets = {path.name: pd.read_csv(path, encoding=text_encoding(path))}
            else:
                sheets = {f"{path.name} / {k}": v for k, v in pd.read_excel(path, sheet_name=None).items()}
        except Exception as exc:
            logger.warning("Could not read %s as a table: %s", path.name, exc)
            continue
        for name, df in sheets.items():
            if not df.empty:
                df.columns = [str(c).strip() for c in df.columns]
                tables.append((name, df))
    return tables


def _describe(tables) -> str:
    out = []
    for i, (name, df) in enumerate(tables):
        columns = []
        for c in df.columns:
            values = df[c].dropna().unique()
            sample = ", ".join(str(v) for v in values[: 20 if len(values) <= 20 else 3])
            columns.append(f"  - {c} ({df[c].dtype}; e.g. {sample[:200]})")
        out.append(f"table {i}: {name}, {len(df)} rows\n" + "\n".join(columns))
    return "\n".join(out)


def _numbers(series: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(series):
        return series
    return pd.to_numeric(series.astype(str).str.replace(r"[,$€£₹\s]", "", regex=True), errors="coerce")


def _column(df: pd.DataFrame, name) -> str:
    for c in df.columns:
        if c.lower() == str(name).strip().lower():
            return c
    raise KeyError(name)


def _filtered(df: pd.DataFrame, spec: dict) -> pd.DataFrame:
    column, op, value = _column(df, spec["column"]), spec["op"], spec["value"]
    text = df[column].astype(str).str.strip().str.lower()
    wanted = str(value).strip().lower()
    if op == "contains":
        return df[text.str.contains(wanted, regex=False)]
    numbers, number = _numbers(df[column]), _numbers(pd.Series([value]))[0]
    if pd.notna(number) and numbers.notna().any():
        left, right = numbers, number
    else:
        left, right = text, wanted
    mask = {"==": left == right, "!=": left != right, ">": left > right, ">=": left >= right,
            "<": left < right, "<=": left <= right}[op]
    return df[mask]


def _format(value) -> str:
    value = float(value)
    return f"{int(value):,}" if value.is_integer() else f"{value:,.2f}"


def run(plan: dict, tables) -> tuple[str, str]:
    """(answer, table name). Raises KeyError/ValueError/IndexError/TypeError when the plan does not fit the data."""
    name, df = tables[int(plan.get("table") or 0)]
    op = plan["op"]
    label = _OPS[op]
    filters = plan.get("filters") or []
    rows = df
    for spec in filters:
        rows = _filtered(rows, spec)
    where = " and ".join(f"{f['column']} {_COMPARE[f['op']]} {f['value']}" for f in filters)
    where = f" where {where}" if where else ""
    if rows.empty:
        return f"No rows in {name}{where}.", name

    column = _column(df, plan["column"]) if op != "count" else None
    skipped = 0
    if column:
        numbers = _numbers(rows[column])
        skipped = int(numbers.isna().sum() - rows[column].isna().sum())
        rows = rows.assign(**{column: numbers}).dropna(subset=[column])
        if rows.empty:
            raise ValueError(f"{column} holds no numbers")
    what = f"{label} {column}" if column else "Number of rows"

    if plan.get("group_by"):
        group = _column(df, plan["group_by"])
        grouped = rows.groupby(group)
        result = grouped.size() if op == "count" else grouped[column].agg(op)
        result = result.sort_values(ascending=op == "min")
        lines = [f"- {key}: **{_format(value)}**" for key, value in result.head(10).items()]
        more = f"\n\nShowing 10 of {len(result)} groups." if len(result) > 10 else ""
        answer = f"**{what} by {group}**{where}:\n\n" + "\n".join(lines) + more
    elif op == "count":
        answer = f"**{what}**{where}: **{len(rows):,}**"
    else:
        value = rows[column].agg(op)
        answer = f"**{what}**{where}: **{_format(value)}**"
        if op in ("min", "max"):
            row = rows[rows[column] == value].iloc[0]
            answer += "\n\nFirst matching row: " + ", ".join(f"{k}: {v}" for k, v in row.items())
    answer += f"\n\nCalculated from {len(rows):,} of {len(df):,} rows in {name}."
    if skipped:
        answer += f" {skipped:,} rows had no number in {column} and were left out."
    return answer, name


def calculate(question: str, paths: list[Path], history: list, ask_model) -> dict | None:
    """None means this is not a spreadsheet calculation, so the question takes the normal path."""
    tables = load_tables(paths)
    if not tables:
        return None
    earlier = "\n".join(q for q, _ in history[-3:]) or "(none)"
    raw = ask_model({"tables": _describe(tables), "history": earlier, "question": question})
    try:
        plan = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
        op = plan["op"]
    except (AttributeError, ValueError, KeyError, TypeError):
        logger.warning("Unreadable calculation plan: %.200s", raw)
        return None
    if op == "none":
        return None
    try:
        answer, name = run(plan, tables)
    except (KeyError, ValueError, IndexError, TypeError) as exc:
        logger.warning("Calculation plan does not fit the data: %s (%s)", plan, exc)
        return {"answer": UNSUPPORTED, "sources": sorted({p.name for p in paths})}
    return {"answer": answer, "sources": [name.split(" / ")[0]]}
