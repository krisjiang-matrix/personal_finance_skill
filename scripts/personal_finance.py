#!/usr/bin/env python3
"""
SQLite-backed personal_finance helpers.

This module intentionally focuses on storage, normalization, and validation.
Category inference rules belong to the skill instructions and reference data,
not to Python keyword heuristics in this file.
"""
import json
import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
REFERENCES_DIR = SKILL_DIR / "references"

PROFILE_JSON_NAME = "profile.json"
DB_NAME = "personal_finance.db"
BUILTIN_CATEGORIES_NAME = "builtin_categories.json"

BUILTIN_CATEGORY_NAMES = [
    "food",
    "transport",
    "housing",
    "utilities",
    "shopping",
    "health",
    "entertainment",
    "travel",
    "education",
    "software",
    "salary",
    "investment",
    "transfer",
    "gift",
    "other",
]

VALID_TRANSACTION_TYPES = {"income", "expense"}
VALID_TRANSACTION_STATUSES = {
    "draft",
    "confirmed",
    "saved",
    "deleted",
    "corrected",
    "pending",
    "cancelled",
}

QUERY_SCHEMA = {
    "profile_file": {
        "path": PROFILE_JSON_NAME,
        "format": "json",
        "fields": {
            "monthly_income": "number|null",
            "monthly_budget": "number|null",
            "goal": "string",
            "default_currency": "3-letter uppercase currency code",
            "sex": "string",
            "age": "string",
            "timezone": "IANA timezone string",
            "nightly_summary_time": "HH:MM local time",
            "large_expense_ratio": "number",
            "single_expense_alert_threshold": "number",
            "created_at": "local ISO 8601 timestamp with timezone offset",
            "updated_at": "local ISO 8601 timestamp with timezone offset",
        },
    },
    "tables": {
        "transactions": {
            "primary_key": "id",
            "columns": {
                "id": "text",
                "type": "income|expense",
                "amount": "positive real",
                "currency": "3-letter uppercase currency code",
                "date": "local date YYYY-MM-DD",
                "merchant": "text",
                "category": "built-in or custom category name",
                "payment_method": "text",
                "notes": "text",
                "location": "text",
                "counterparty": "text",
                "created_at": "local ISO 8601 timestamp with timezone offset",
                "source_text": "text",
                "status": "draft|confirmed|saved|deleted|corrected|pending|cancelled",
            },
            "default_order": "ORDER BY date DESC, created_at DESC",
        },
        "categories": {
            "primary_key": "name",
            "columns": {
                "name": "text",
                "definition": "text",
                "parent_category": "text",
                "examples": "text",
                "created_at": "local ISO 8601 timestamp with timezone offset",
            },
            "default_order": "ORDER BY name ASC",
        },
    },
}
DEFAULT_DATA_DIR = SKILL_DIR / "personal_finance"


def _candidate_user_dirs() -> list[Path]:
    env = __import__("os").environ
    explicit_var_names = ["PERSONAL_FINANCE_DATA_DIR"]
    candidates: list[Path] = []
    for var_name in explicit_var_names:
        value = _sanitize_text(env.get(var_name))
        if value:
            candidates.append(Path(value).expanduser())

    candidates.append(DEFAULT_DATA_DIR)
    return candidates


def _resolve_user_dir() -> Path:
    candidates = _candidate_user_dirs()
    env = __import__("os").environ
    explicit_candidates = [
        Path(_sanitize_text(env.get(var_name))).expanduser()
        for var_name in ["PERSONAL_FINANCE_DATA_DIR"]
        if _sanitize_text(env.get(var_name))
    ]

    for candidate in explicit_candidates:
        candidate.mkdir(parents=True, exist_ok=True)
        return candidate

    for candidate in candidates:
        if candidate.exists():
            candidate.mkdir(parents=True, exist_ok=True)
            return candidate

    chosen = candidates[0]
    chosen.mkdir(parents=True, exist_ok=True)
    return chosen


def PROFILE_JSON_PATH() -> Path:
    return _resolve_user_dir() / PROFILE_JSON_NAME


def DB_PATH() -> Path:
    return _resolve_user_dir() / DB_NAME


def BUILTIN_CATEGORIES_PATH() -> Path:
    return REFERENCES_DIR / BUILTIN_CATEGORIES_NAME


def _connect() -> sqlite3.Connection:
    path = DB_PATH()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def _local_now() -> datetime:
    return datetime.now().astimezone()


def _local_now_iso() -> str:
    return _local_now().isoformat(timespec="seconds")


def _local_today_iso() -> str:
    return _local_now().date().isoformat()


def _detect_local_timezone() -> str:
    tzinfo = _local_now().tzinfo
    name = getattr(tzinfo, "key", None) or str(tzinfo or "")
    return name or "UTC"


def _parse_datetime_to_local(value: str) -> datetime:
    s = str(value or "").strip()
    if not s:
        raise ValueError("timestamp is empty")
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
            dt = datetime.fromisoformat(f"{s}T00:00:00")
        else:
            raise ValueError(f"invalid timestamp: {value}")
    return dt.astimezone() if dt.tzinfo else dt.astimezone()


def _normalize_local_timestamp(value: str | None) -> str:
    if not value:
        return _local_now_iso()
    return _parse_datetime_to_local(value).isoformat(timespec="seconds")


def _normalize_local_date(value: str | None) -> str:
    if not value:
        return _local_today_iso()
    s = str(value).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return s
    return _parse_datetime_to_local(s).date().isoformat()


def _sanitize_text(value: str | None) -> str:
    s = str(value or "")
    s = s.replace("\r", " ").replace("\n", " ").strip()
    return re.sub(r"\s+", " ", s)


def _parse_number(value) -> float | None:
    s = _sanitize_text(value)
    if not s:
        return None
    try:
        return float(s)
    except Exception:
        return None


def _validate_non_negative(name: str, value) -> float | None:
    parsed = _parse_number(value)
    if parsed is None:
        return None
    if parsed < 0:
        raise ValueError(f"{name} must be non-negative")
    return parsed


def _validate_positive(name: str, value) -> float:
    parsed = _parse_number(value)
    if parsed is None:
        raise ValueError(f"{name} must be numeric")
    if parsed <= 0:
        raise ValueError(f"{name} must be positive")
    return parsed


def _validate_currency(value: str) -> str:
    currency = _sanitize_text(value).upper()
    if not re.fullmatch(r"[A-Z]{3}", currency):
        raise ValueError("currency must be a 3-letter uppercase code")
    return currency


def _validate_age(value: str | None) -> str:
    age = _sanitize_text(value)
    if age and not re.fullmatch(r"[1-9]\d*", age):
        raise ValueError("age must be a positive integer")
    return age


def _validate_time_hhmm(value: str | None) -> str:
    time_value = _sanitize_text(value) or "21:30"
    if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", time_value):
        raise ValueError("nightly_summary_time must be HH:MM")
    return time_value


def _load_builtin_categories() -> list[dict]:
    path = BUILTIN_CATEGORIES_PATH()
    if not path.exists():
        return [{"name": name, "definition": "", "parent_category": "", "examples": []} for name in BUILTIN_CATEGORY_NAMES]
    data = json.loads(path.read_text(encoding="utf-8"))
    categories = data.get("categories", [])
    result = []
    for item in categories:
        name = _sanitize_text(item.get("name"))
        if not name:
            continue
        result.append(
            {
                "name": name,
                "definition": _sanitize_text(item.get("definition")),
                "parent_category": _sanitize_text(item.get("parent_category")),
                "examples": [x for x in (_sanitize_text(example) for example in item.get("examples", [])) if x],
            }
        )
    return result


def _builtin_category_names() -> set[str]:
    names = {item["name"] for item in _load_builtin_categories()}
    return names or set(BUILTIN_CATEGORY_NAMES)


def ensure_db() -> Path:
    db_path = DB_PATH()
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS categories (
                name TEXT PRIMARY KEY,
                definition TEXT NOT NULL DEFAULT '',
                parent_category TEXT NOT NULL DEFAULT '',
                examples TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS transactions (
                id TEXT PRIMARY KEY,
                type TEXT NOT NULL,
                amount REAL NOT NULL,
                currency TEXT NOT NULL,
                date TEXT NOT NULL,
                merchant TEXT NOT NULL,
                category TEXT NOT NULL,
                payment_method TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT '',
                location TEXT NOT NULL DEFAULT '',
                counterparty TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                source_text TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_transactions_date ON transactions(date);
            CREATE INDEX IF NOT EXISTS idx_transactions_type ON transactions(type);
            CREATE INDEX IF NOT EXISTS idx_transactions_category ON transactions(category);
            """
        )
        _seed_builtin_categories(conn)
    return db_path


def _seed_builtin_categories(conn: sqlite3.Connection) -> None:
    created_at = _local_now_iso()
    for item in _load_builtin_categories():
        conn.execute(
            """
            INSERT INTO categories (name, definition, parent_category, examples, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                definition=excluded.definition,
                parent_category=excluded.parent_category,
                examples=excluded.examples
            """,
            (
                item["name"],
                item["definition"],
                item["parent_category"],
                "; ".join(item["examples"]),
                created_at,
            ),
        )


def get_query_schema() -> dict:
    return QUERY_SCHEMA


def write_query_schema_file(path: Path | None = None) -> Path:
    output = path or (REFERENCES_DIR / "query_schema.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(QUERY_SCHEMA, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return output


def init_profile(
    default_currency,
    monthly_income=None,
    monthly_budget=None,
    goal="",
    sex="",
    age="",
    timezone=None,
    nightly_summary_time="21:30",
    large_expense_ratio=1.5,
    single_expense_alert_threshold=500,
):
    now = _local_now_iso()
    profile = {
        "monthly_income": _validate_non_negative("monthly_income", monthly_income),
        "monthly_budget": _validate_non_negative("monthly_budget", monthly_budget),
        "goal": _sanitize_text(goal),
        "default_currency": _validate_currency(default_currency),
        "sex": _sanitize_text(sex),
        "age": _validate_age(age),
        "timezone": _sanitize_text(timezone) or _detect_local_timezone(),
        "nightly_summary_time": _validate_time_hhmm(nightly_summary_time),
        "large_expense_ratio": _validate_positive("large_expense_ratio", large_expense_ratio),
        "single_expense_alert_threshold": _validate_non_negative(
            "single_expense_alert_threshold", single_expense_alert_threshold
        ),
        "created_at": now,
        "updated_at": now,
    }
    path = PROFILE_JSON_PATH()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(profile, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ensure_db()
    write_query_schema_file()
    return path


def read_profile() -> dict:
    path = PROFILE_JSON_PATH()
    if not path.exists():
        raise FileNotFoundError(f"profile.json not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    return {
        "monthly_income": _validate_non_negative("monthly_income", data.get("monthly_income")),
        "monthly_budget": _validate_non_negative("monthly_budget", data.get("monthly_budget")),
        "goal": _sanitize_text(data.get("goal")),
        "default_currency": _validate_currency(data.get("default_currency")),
        "sex": _sanitize_text(data.get("sex")),
        "age": _validate_age(data.get("age")),
        "timezone": _sanitize_text(data.get("timezone")) or _detect_local_timezone(),
        "nightly_summary_time": _validate_time_hhmm(data.get("nightly_summary_time")),
        "large_expense_ratio": _validate_positive(
            "large_expense_ratio", data.get("large_expense_ratio") if data.get("large_expense_ratio") is not None else 1.5
        ),
        "single_expense_alert_threshold": _validate_non_negative(
            "single_expense_alert_threshold",
            data.get("single_expense_alert_threshold") if data.get("single_expense_alert_threshold") is not None else 500,
        ),
        "created_at": _normalize_local_timestamp(data.get("created_at")),
        "updated_at": _normalize_local_timestamp(data.get("updated_at") or data.get("created_at")),
    }


def upsert_category(name, definition="", parent_category="", examples="", created_at=None):
    ensure_db()
    clean_name = _sanitize_text(name)
    if not clean_name:
        raise ValueError("category name is required")
    if not _sanitize_text(definition):
        raise ValueError("category definition is required")
    if not _sanitize_text(parent_category):
        raise ValueError("parent_category is required")
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO categories (name, definition, parent_category, examples, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                definition=excluded.definition,
                parent_category=excluded.parent_category,
                examples=excluded.examples,
                created_at=excluded.created_at
            """,
            (
                clean_name,
                _sanitize_text(definition),
                _sanitize_text(parent_category),
                _sanitize_text(examples),
                _normalize_local_timestamp(created_at),
            ),
        )


def list_categories() -> list[dict]:
    ensure_db()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT name, definition, parent_category, examples, created_at FROM categories ORDER BY name ASC"
        ).fetchall()
    return [dict(row) for row in rows]


def _allowed_category_names() -> set[str]:
    ensure_db()
    with _connect() as conn:
        rows = conn.execute("SELECT name FROM categories").fetchall()
    names = {row["name"] for row in rows}
    return names | _builtin_category_names()


def normalize_transaction(tx: dict) -> dict:
    if not isinstance(tx, dict):
        raise TypeError("tx must be a dict")
    tx_id = _sanitize_text(tx.get("id"))
    if not tx_id:
        raise ValueError("missing required transaction field: id")

    tx_type = _sanitize_text(tx.get("type")).lower()
    if tx_type not in VALID_TRANSACTION_TYPES:
        raise ValueError("type must be income or expense")

    amount = _validate_positive("amount", tx.get("amount"))
    currency = _validate_currency(tx.get("currency"))
    created_at = _normalize_local_timestamp(tx.get("created_at"))
    tx_date = _normalize_local_date(tx.get("date") or created_at)

    merchant_default = "未命名收入" if tx_type == "income" else "未命名消费"
    merchant = _sanitize_text(tx.get("merchant")) or merchant_default
    notes = _sanitize_text(tx.get("notes"))
    source_text = _sanitize_text(tx.get("source_text"))

    category = _sanitize_text(tx.get("category"))
    if not category:
        raise ValueError("category is required; infer it before calling append_transaction")
    if category not in _allowed_category_names():
        raise ValueError(f"unknown category: {category}")

    status = _sanitize_text(tx.get("status")) or "confirmed"
    if status not in VALID_TRANSACTION_STATUSES:
        raise ValueError(f"status must be one of: {', '.join(sorted(VALID_TRANSACTION_STATUSES))}")

    return {
        "id": tx_id,
        "type": tx_type,
        "amount": amount,
        "currency": currency,
        "date": tx_date,
        "merchant": merchant,
        "category": category,
        "payment_method": _sanitize_text(tx.get("payment_method")),
        "notes": notes,
        "location": _sanitize_text(tx.get("location")),
        "counterparty": _sanitize_text(tx.get("counterparty")),
        "created_at": created_at,
        "source_text": source_text,
        "status": status,
    }


def append_transaction(tx: dict) -> Path:
    ensure_db()
    normalized = normalize_transaction(tx)
    with _connect() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO transactions (
                id, type, amount, currency, date, merchant, category, payment_method,
                notes, location, counterparty, created_at, source_text, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                normalized["id"],
                normalized["type"],
                normalized["amount"],
                normalized["currency"],
                normalized["date"],
                normalized["merchant"],
                normalized["category"],
                normalized["payment_method"],
                normalized["notes"],
                normalized["location"],
                normalized["counterparty"],
                normalized["created_at"],
                normalized["source_text"],
                normalized["status"],
            ),
        )
    write_query_schema_file()
    return DB_PATH()


def list_transactions(limit=10, tx_type=None):
    ensure_db()
    sql = """
        SELECT id, type, amount, currency, date, merchant, category, payment_method,
               notes, location, counterparty, created_at, source_text, status
        FROM transactions
    """
    params = []
    if tx_type:
        sql += " WHERE type = ?"
        params.append(tx_type)
    sql += " ORDER BY date DESC, created_at DESC"
    if limit:
        sql += " LIMIT ?"
        params.append(int(limit))
    with _connect() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(row) for row in rows]


def query_transactions_sql(sql: str, params: tuple | list | None = None):
    ensure_db()
    if not re.match(r"^\s*select\b", sql, flags=re.IGNORECASE):
        raise ValueError("only SELECT queries are allowed")
    with _connect() as conn:
        rows = conn.execute(sql, params or ()).fetchall()
    return [dict(row) for row in rows]


def preview_profile_compact(profile: dict) -> str:
    if not isinstance(profile, dict):
        raise TypeError("profile must be a dict")
    parts = []
    for key in [
        "monthly_income",
        "monthly_budget",
        "goal",
        "default_currency",
        "sex",
        "age",
        "timezone",
        "nightly_summary_time",
        "large_expense_ratio",
        "single_expense_alert_threshold",
        "created_at",
        "updated_at",
    ]:
        value = profile.get(key)
        if value is None:
            continue
        text = str(value).strip()
        if text:
            parts.append(f"{key}:{text}")
    return ",".join(parts)


def _print_json(data) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _usage() -> str:
    return (
        "Usage:\n"
        "  personal_finance.py init-profile DEFAULT_CURRENCY [monthly_income] [monthly_budget] [goal]\n"
        "  personal_finance.py ensure-db\n"
        "  personal_finance.py read-profile\n"
        "  personal_finance.py list-categories\n"
        "  personal_finance.py list-transactions [limit] [type]\n"
        "  personal_finance.py write-query-schema\n"
        "  personal_finance.py data-dir\n"
    )


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(_usage())
        return 2

    command = argv[1]

    if command == "init-profile":
        if len(argv) < 3:
            print(_usage())
            return 2
        default_currency = argv[2]
        monthly_income = argv[3] if len(argv) > 3 else None
        monthly_budget = argv[4] if len(argv) > 4 else None
        goal = argv[5] if len(argv) > 5 else ""
        path = init_profile(default_currency, monthly_income, monthly_budget, goal)
        print(f"Wrote {path}")
        return 0

    if command == "ensure-db":
        print(ensure_db())
        return 0

    if command == "read-profile":
        _print_json(read_profile())
        return 0

    if command == "list-categories":
        _print_json(list_categories())
        return 0

    if command == "list-transactions":
        limit = int(argv[2]) if len(argv) > 2 and argv[2] else 10
        tx_type = argv[3] if len(argv) > 3 and argv[3] else None
        _print_json(list_transactions(limit=limit, tx_type=tx_type))
        return 0

    if command == "write-query-schema":
        print(write_query_schema_file())
        return 0

    if command == "data-dir":
        print(_resolve_user_dir())
        return 0

    print(_usage())
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
