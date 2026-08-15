from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException

from .database import Database
from .models import (
    ReleaseRequest,
    ReleaseResult,
    TransactionRequest,
    TransactionResult,
)
from .processor import TransactionProcessor
from .store import SqliteFingerprintStore, TransactionRepository

app = FastAPI(
    title="Transaction Fingerprint Service",
    description=(
        "Generates fingerprints for domestic and cross-border transactions, "
        "with manual release, masked accounts, and re-hold rules."
    ),
    version="1.1.0",
)


def get_database() -> Database:
    return Database()


def get_processor(database: Database = Depends(get_database)) -> TransactionProcessor:
    return TransactionProcessor(
        store=SqliteFingerprintStore(database),
        transaction_repository=TransactionRepository(database),
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/v1/transactions", response_model=TransactionResult)
def submit_transaction(
    request: TransactionRequest,
    processor: TransactionProcessor = Depends(get_processor),
) -> TransactionResult:
    return processor.process(request)


@app.post("/api/v1/transactions/{transaction_id}/release", response_model=ReleaseResult)
def release_transaction(
    transaction_id: str,
    body: ReleaseRequest,
    processor: TransactionProcessor = Depends(get_processor),
) -> ReleaseResult:
    try:
        return processor.release(transaction_id, body.released_by)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/v1/transactions/{transaction_id}")
def get_transaction(
    transaction_id: str,
    database: Database = Depends(get_database),
) -> dict:
    repository = TransactionRepository(database)
    record = repository.get(transaction_id)

    if record is None:
        raise HTTPException(status_code=404, detail="Transaction not found")

    return record


@app.get("/api/v1/fingerprints/{fingerprint}")
def get_fingerprint(
    fingerprint: str,
    database: Database = Depends(get_database),
) -> dict:
    store = SqliteFingerprintStore(database)
    record = store.get(fingerprint)

    if record is None:
        raise HTTPException(status_code=404, detail="Fingerprint not found")

    return {
        "fingerprint": record.fingerprint,
        "mandatory_fields": record.mandatory_fields,
        "corridor_status": record.corridor_status.value,
        "baseline_amount": record.baseline_amount,
        "baseline_currency": record.baseline_currency,
        "first_seen_at": record.first_seen_at.isoformat(),
        "last_seen_at": record.last_seen_at.isoformat(),
        "seen_count": record.seen_count,
    }
