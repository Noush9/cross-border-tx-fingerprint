from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Protocol

from .accounts import mask_account_number
from .database import Database, utc_now
from .models import CorridorStatus, TransactionRequest, TransactionResult, TransactionStatus


@dataclass
class FingerprintRecord:
    fingerprint: str
    mandatory_fields: dict[str, str]
    first_seen_at: datetime
    last_seen_at: datetime
    seen_count: int = 1
    corridor_status: CorridorStatus = CorridorStatus.PENDING
    baseline_amount: float | None = None
    baseline_currency: str | None = None


class FingerprintStore(Protocol):
    def get(self, fingerprint: str) -> FingerprintRecord | None: ...

    def register(
        self, fingerprint: str, mandatory_fields: dict[str, str] | None = None
    ) -> FingerprintRecord: ...

    def approve_corridor(
        self, fingerprint: str, amount: float, currency: str
    ) -> FingerprintRecord: ...


def _record_from_row(row: Any) -> FingerprintRecord:
    return FingerprintRecord(
        fingerprint=row["fingerprint"],
        mandatory_fields=json.loads(row["mandatory_fields_json"]),
        first_seen_at=datetime.fromisoformat(row["first_seen_at"]),
        last_seen_at=datetime.fromisoformat(row["last_seen_at"]),
        seen_count=row["seen_count"],
        corridor_status=CorridorStatus(row["corridor_status"]),
        baseline_amount=row["baseline_amount"],
        baseline_currency=row["baseline_currency"],
    )


def _masked_request_payload(request: TransactionRequest) -> dict[str, Any]:
    payload = request.model_dump()
    payload["sender_account_number"] = mask_account_number(request.sender_account_number)
    payload["receiver_account_number"] = mask_account_number(
        request.receiver_account_number
    )
    payload["payment_rail"] = request.payment_rail.value
    return payload


class InMemoryFingerprintStore:
    """In-memory store useful for unit tests."""

    def __init__(self) -> None:
        self._records: dict[str, FingerprintRecord] = {}

    def get(self, fingerprint: str) -> FingerprintRecord | None:
        return self._records.get(fingerprint)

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

    def approve_corridor(
        self, fingerprint: str, amount: float, currency: str
    ) -> FingerprintRecord:
        record = self._records.get(fingerprint)
        if record is None:
            raise ValueError(f"Unknown fingerprint: {fingerprint}")

        record.corridor_status = CorridorStatus.APPROVED
        record.baseline_amount = amount
        record.baseline_currency = currency.upper()
        record.last_seen_at = utc_now()
        return record


class SqliteFingerprintStore:
    def __init__(self, database: Database) -> None:
        self.database = database

    def get(self, fingerprint: str) -> FingerprintRecord | None:
        with self.database.cursor() as cursor:
            row = cursor.execute(
                "SELECT * FROM fingerprints WHERE fingerprint = ?",
                (fingerprint,),
            ).fetchone()

        if row is None:
            return None

        return _record_from_row(row)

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
                        fingerprint, mandatory_fields_json, first_seen_at, last_seen_at,
                        seen_count, corridor_status
                    ) VALUES (?, ?, ?, ?, 1, ?)
                    """,
                    (fingerprint, fields_json, now, now, CorridorStatus.PENDING.value),
                )
                return FingerprintRecord(
                    fingerprint=fingerprint,
                    mandatory_fields=mandatory_fields or {},
                    first_seen_at=datetime.fromisoformat(now),
                    last_seen_at=datetime.fromisoformat(now),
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

        record = _record_from_row(row)
        record.last_seen_at = datetime.fromisoformat(now)
        record.seen_count = seen_count
        return record

    def approve_corridor(
        self, fingerprint: str, amount: float, currency: str
    ) -> FingerprintRecord:
        now = utc_now().isoformat()
        currency = currency.upper()

        with self.database.cursor() as cursor:
            row = cursor.execute(
                "SELECT * FROM fingerprints WHERE fingerprint = ?",
                (fingerprint,),
            ).fetchone()
            if row is None:
                raise ValueError(f"Unknown fingerprint: {fingerprint}")

            cursor.execute(
                """
                UPDATE fingerprints
                SET corridor_status = ?, baseline_amount = ?, baseline_currency = ?, last_seen_at = ?
                WHERE fingerprint = ?
                """,
                (
                    CorridorStatus.APPROVED.value,
                    amount,
                    currency,
                    now,
                    fingerprint,
                ),
            )

        record = _record_from_row(row)
        record.corridor_status = CorridorStatus.APPROVED
        record.baseline_amount = amount
        record.baseline_currency = currency
        record.last_seen_at = datetime.fromisoformat(now)
        return record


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
                    json.dumps(_masked_request_payload(request), sort_keys=True),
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

        return self._row_to_dict(row)

    def update_status(
        self,
        transaction_id: str,
        status: TransactionStatus,
        released_by: str | None = None,
    ) -> dict[str, Any] | None:
        released_at = utc_now().isoformat() if released_by else None

        with self.database.cursor() as cursor:
            row = cursor.execute(
                "SELECT * FROM transactions WHERE transaction_id = ?",
                (transaction_id,),
            ).fetchone()
            if row is None:
                return None

            cursor.execute(
                """
                UPDATE transactions
                SET status = ?, released_by = ?, released_at = ?
                WHERE transaction_id = ?
                """,
                (status.value, released_by, released_at, transaction_id),
            )

            updated = cursor.execute(
                "SELECT * FROM transactions WHERE transaction_id = ?",
                (transaction_id,),
            ).fetchone()

        return self._row_to_dict(updated)

    def count_recent_by_fingerprint(
        self, fingerprint: str, window_hours: int = 24
    ) -> int:
        cutoff = (utc_now() - timedelta(hours=window_hours)).isoformat()
        with self.database.cursor() as cursor:
            row = cursor.execute(
                """
                SELECT COUNT(*) AS count
                FROM transactions
                WHERE fingerprint = ? AND created_at >= ?
                """,
                (fingerprint, cutoff),
            ).fetchone()
        return int(row["count"])

    @staticmethod
    def _row_to_dict(row: Any) -> dict[str, Any]:
        return {
            "transaction_id": row["transaction_id"],
            "fingerprint": row["fingerprint"],
            "status": row["status"],
            "is_domestic": bool(row["is_domestic"]),
            "request": json.loads(row["request_json"]),
            "details": json.loads(row["details_json"]),
            "created_at": row["created_at"],
            "released_by": row["released_by"],
            "released_at": row["released_at"],
        }
