from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "transactions.db"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _ensure_column(
    connection: sqlite3.Connection, table: str, column: str, definition: str
) -> None:
    columns = {
        row["name"]
        for row in connection.execute(f"PRAGMA table_info({table})").fetchall()
    }
    if column not in columns:
        connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS fingerprints (
            fingerprint TEXT PRIMARY KEY,
            mandatory_fields_json TEXT NOT NULL,
            first_seen_at TEXT NOT NULL,
            last_seen_at TEXT NOT NULL,
            seen_count INTEGER NOT NULL DEFAULT 1,
            corridor_status TEXT NOT NULL DEFAULT 'PENDING',
            baseline_amount REAL,
            baseline_currency TEXT
        );

        CREATE TABLE IF NOT EXISTS transactions (
            transaction_id TEXT PRIMARY KEY,
            fingerprint TEXT NOT NULL,
            status TEXT NOT NULL,
            is_domestic INTEGER NOT NULL,
            request_json TEXT NOT NULL,
            details_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            released_by TEXT,
            released_at TEXT,
            FOREIGN KEY (fingerprint) REFERENCES fingerprints (fingerprint)
        );

        CREATE INDEX IF NOT EXISTS idx_transactions_fingerprint
            ON transactions (fingerprint);

        CREATE INDEX IF NOT EXISTS idx_transactions_fingerprint_created_at
            ON transactions (fingerprint, created_at);
        """
    )

    _ensure_column(connection, "fingerprints", "corridor_status", "TEXT NOT NULL DEFAULT 'PENDING'")
    _ensure_column(connection, "fingerprints", "baseline_amount", "REAL")
    _ensure_column(connection, "fingerprints", "baseline_currency", "TEXT")
    _ensure_column(connection, "transactions", "released_by", "TEXT")
    _ensure_column(connection, "transactions", "released_at", "TEXT")

    connection.commit()


class Database:
    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path or os.getenv("DATABASE_PATH", DEFAULT_DB_PATH))
        self._connection = _connect(self.db_path)
        init_schema(self._connection)

    @contextmanager
    def cursor(self) -> Iterator[sqlite3.Cursor]:
        cursor = self._connection.cursor()
        try:
            yield cursor
            self._connection.commit()
        except Exception:
            self._connection.rollback()
            raise
        finally:
            cursor.close()

    def close(self) -> None:
        self._connection.close()
