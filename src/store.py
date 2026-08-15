from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol

from .database import Database, utc_now
from .models import TransactionRequest, TransactionResult


@dataclass
class FingerprintRecord:
    fingerprint: str
    mandatory_fields: dict[str, str]
    first_seen_at: datetime
    last_seen_at: datetime
    seen_count: int = 1


class FingerprintStore(Protocol):
    def has(self, fingerprint: str) -> bool: ...

    def register(
        self, fingerprint: str, mandatory_fields: dict[str, str] | None = None
    ) -> FingerprintRecord: ...

    def get(self, fingerprint: str) -> FingerprintRecord | None: ...


class InMemoryFingerprintStore:
    """In-memory store useful for unit tests."""

    def __init__(self) -> None:
        self._records: dict[str, FingerprintRecord] = {}

    def has(self, fingerprint: str) -> bool:
        return fingerprint in self._records

    def register(
        self, fingerprint: str, mandatory_fields: dict[str, str] | None = None
    ) -> FingerprintRecord:
        now = utc_now()
        existing = self._records.get(fingerprint)

        if existing is None:
            record = FingerprintRecord(
                fingerprint=fingerprint,
                mandatory_fields=mandatory_fields or {},
                first_seen_at=now,
                last_seen_at=now,
            )
            self._records[fingerprint] = record
            return record

        existing.last_seen_at = now
        existing.seen_count += 1
        return existing

    def get(self, fingerprint: str) -> FingerprintRecord | None:
        return self._records.get(fingerprint)


class SqliteFingerprintStore:
    def __init__(self, database: Database) -> None:
        self.database = database

    def has(self, fingerprint: str) -> bool:
        with self.database.cursor() as cursor:
            row = cursor.execute(
                "SELECT 1 FROM fingerprints WHERE fingerprint = ?",
                (fingerprint,),
            ).fetchone()
        return row is not None

    def register(
        self, fingerprint: str, mandatory_fields: dict[str, str] | None = None
    ) -> FingerprintRecord:
        now = utc_now().isoformat()
        fields_json = json.dumps(mandatory_fields or {}, sort_keys=True)

        with self.database.cursor() as cursor:
            row = cursor.execute(
                "SELECT * FROM fingerprints WHERE fingerprint = ?",
                (fingerprint,),
            ).fetchone()

            if row is None:
                cursor.execute(
                    """
                    INSERT INTO fingerprints (
                        fingerprint, mandatory_fields_json, first_seen_at, last_seen_at, seen_count
                    ) VALUES (?, ?, ?, ?, 1)
                    """,
                    (fingerprint, fields_json, now, now),
                )
                return FingerprintRecord(
                    fingerprint=fingerprint,
                    mandatory_fields=mandatory_fields or {},
                    first_seen_at=datetime.fromisoformat(now),
                    last_seen_at=datetime.fromisoformat(now),
                    seen_count=1,
                )

            seen_count = row["seen_count"] + 1
            cursor.execute(
                """
                UPDATE fingerprints
                SET last_seen_at = ?, seen_count = ?
                WHERE fingerprint = ?
                """,
                (now, seen_count, fingerprint),
            )

        return FingerprintRecord(
            fingerprint=fingerprint,
            mandatory_fields=json.loads(row["mandatory_fields_json"]),
            first_seen_at=datetime.fromisoformat(row["first_seen_at"]),
            last_seen_at=datetime.fromisoformat(now),
            seen_count=seen_count,
        )

    def get(self, fingerprint: str) -> FingerprintRecord | None:
        with self.database.cursor() as cursor:
            row = cursor.execute(
                "SELECT * FROM fingerprints WHERE fingerprint = ?",
                (fingerprint,),
            ).fetchone()

        if row is None:
            return None

        return FingerprintRecord(
            fingerprint=row["fingerprint"],
            mandatory_fields=json.loads(row["mandatory_fields_json"]),
            first_seen_at=datetime.fromisoformat(row["first_seen_at"]),
            last_seen_at=datetime.fromisoformat(row["last_seen_at"]),
            seen_count=row["seen_count"],
        )


class TransactionRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def save(self, request: TransactionRequest, result: TransactionResult) -> None:
        with self.database.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO transactions (
                    transaction_id, fingerprint, status, is_domestic,
                    request_json, details_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result.transaction_id,
                    result.fingerprint,
                    result.status.value,
                    int(result.is_domestic),
                    request.model_dump_json(),
                    json.dumps(result.details, sort_keys=True),
                    utc_now().isoformat(),
                ),
            )

    def get(self, transaction_id: str) -> dict[str, Any] | None:
        with self.database.cursor() as cursor:
            row = cursor.execute(
                "SELECT * FROM transactions WHERE transaction_id = ?",
                (transaction_id,),
            ).fetchone()

        if row is None:
            return None

        return {
            "transaction_id": row["transaction_id"],
            "fingerprint": row["fingerprint"],
            "status": row["status"],
            "is_domestic": bool(row["is_domestic"]),
            "request": json.loads(row["request_json"]),
            "details": json.loads(row["details_json"]),
            "created_at": row["created_at"],
        }
