from __future__ import annotations

from uuid import uuid4

from .fingerprint import (
    build_fingerprint_payload,
    fingerprint_metadata,
    generate_fingerprint,
    is_domestic,
)
from .models import TransactionRequest, TransactionResult, TransactionStatus
from .store import FingerprintStore, InMemoryFingerprintStore, TransactionRepository


class TransactionProcessor:
    """
    Process transactions and decide whether to hold or autopass.

    Every transaction gets a fingerprint. The first time a sender sends to a
    receiver for a given corridor (including account numbers and payment rail),
    the transaction is held. Repeat transactions with the same fingerprint autopass.
    """

    def __init__(
        self,
        store: FingerprintStore | None = None,
        transaction_repository: TransactionRepository | None = None,
    ) -> None:
        self.store = store or InMemoryFingerprintStore()
        self.transaction_repository = transaction_repository

    def process(self, request: TransactionRequest) -> TransactionResult:
        fingerprint = generate_fingerprint(request)
        metadata = fingerprint_metadata(request)
        mandatory_fields = build_fingerprint_payload(request)
        domestic = is_domestic(request)

        if self.store.has(fingerprint):
            self.store.register(fingerprint, mandatory_fields)
            status = TransactionStatus.AUTO_PASSED
            reason = (
                "Known sender-receiver corridor; transaction autopassed without hold."
            )
        else:
            self.store.register(fingerprint, mandatory_fields)
            status = TransactionStatus.HELD
            reason = (
                "First transaction for this sender-receiver corridor; held for review."
            )

        result = TransactionResult(
            transaction_id=str(uuid4()),
            fingerprint=fingerprint,
            status=status,
            is_domestic=domestic,
            details={
                "reason": reason,
                **metadata,
            },
        )

        if self.transaction_repository is not None:
            self.transaction_repository.save(request, result)

        return result
