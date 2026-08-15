from __future__ import annotations

from uuid import uuid4

from .fingerprint import (
    build_display_fields,
    fingerprint_metadata,
    generate_fingerprint,
    is_domestic,
)
from .models import (
    CorridorStatus,
    ReleaseResult,
    TransactionRequest,
    TransactionResult,
    TransactionStatus,
)
from .rules import ReholdRules, evaluate_rehold_rules, load_rehold_rules
from .store import FingerprintStore, InMemoryFingerprintStore, TransactionRepository


class TransactionProcessor:
    """
    Process transactions and decide whether to hold or autopass.

    First transaction on a corridor is held until manually released. Approved
    corridors autopass unless amount or velocity re-hold rules trigger.
    """

    def __init__(
        self,
        store: FingerprintStore | None = None,
        transaction_repository: TransactionRepository | None = None,
        rules: ReholdRules | None = None,
    ) -> None:
        self.store = store or InMemoryFingerprintStore()
        self.transaction_repository = transaction_repository
        self.rules = rules or load_rehold_rules()

    def process(self, request: TransactionRequest) -> TransactionResult:
        fingerprint = generate_fingerprint(request)
        metadata = fingerprint_metadata(request)
        display_fields = build_display_fields(request)
        domestic = is_domestic(request)
        existing = self.store.get(fingerprint)

        if existing is None:
            self.store.register(fingerprint, display_fields)
            status = TransactionStatus.HELD
            reason = "First transaction for this corridor; held for manual review."
        elif existing.corridor_status != CorridorStatus.APPROVED:
            self.store.register(fingerprint, display_fields)
            status = TransactionStatus.HELD
            reason = "Corridor pending manual approval."
        else:
            recent_count = 0
            if self.transaction_repository is not None:
                recent_count = self.transaction_repository.count_recent_by_fingerprint(
                    fingerprint, self.rules.velocity_window_hours
                )

            rehold_reason = evaluate_rehold_rules(
                request, existing, recent_count, self.rules
            )
            self.store.register(fingerprint, display_fields)

            if rehold_reason:
                status = TransactionStatus.HELD
                reason = rehold_reason
            else:
                status = TransactionStatus.AUTO_PASSED
                reason = "Approved corridor; transaction autopassed."

        result = TransactionResult(
            transaction_id=str(uuid4()),
            fingerprint=fingerprint,
            status=status,
            is_domestic=domestic,
            details={
                "reason": reason,
                "corridor_status": (
                    existing.corridor_status.value
                    if existing is not None
                    else CorridorStatus.PENDING.value
                ),
                **metadata,
            },
        )

        if self.transaction_repository is not None:
            self.transaction_repository.save(request, result)

        return result

    def release(self, transaction_id: str, released_by: str) -> ReleaseResult:
        if self.transaction_repository is None:
            raise ValueError("Transaction repository is required for release.")

        record = self.transaction_repository.get(transaction_id)
        if record is None:
            raise LookupError(f"Transaction not found: {transaction_id}")

        if record["status"] != TransactionStatus.HELD.value:
            raise ValueError(
                f"Only held transactions can be released; current status is {record['status']}."
            )

        request_data = record["request"]
        amount = float(request_data["amount"])
        currency = str(request_data["currency"])
        fingerprint = record["fingerprint"]

        self.store.approve_corridor(fingerprint, amount, currency)
        updated = self.transaction_repository.update_status(
            transaction_id,
            TransactionStatus.RELEASED,
            released_by=released_by,
        )
        if updated is None:
            raise LookupError(f"Transaction not found: {transaction_id}")

        return ReleaseResult(
            transaction_id=transaction_id,
            fingerprint=fingerprint,
            status=TransactionStatus.RELEASED,
            corridor_status=CorridorStatus.APPROVED,
            released_by=released_by,
            released_at=updated["released_at"],
        )
