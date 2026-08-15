from __future__ import annotations

import os
from dataclasses import dataclass

from .models import TransactionRequest
from .store import FingerprintRecord


@dataclass(frozen=True)
class ReholdRules:
    amount_variance_pct: float = 0.20
    max_transactions_per_24h: int = 5
    velocity_window_hours: int = 24


def load_rehold_rules() -> ReholdRules:
    return ReholdRules(
        amount_variance_pct=float(os.getenv("AMOUNT_VARIANCE_PCT", "0.20")),
        max_transactions_per_24h=int(os.getenv("MAX_TXNS_PER_24H", "5")),
        velocity_window_hours=int(os.getenv("VELOCITY_WINDOW_HOURS", "24")),
    )


def evaluate_rehold_rules(
    request: TransactionRequest,
    record: FingerprintRecord,
    recent_transaction_count: int,
    rules: ReholdRules | None = None,
) -> str | None:
    rules = rules or load_rehold_rules()

    if record.baseline_amount is not None and record.baseline_currency == request.currency:
        lower = record.baseline_amount * (1 - rules.amount_variance_pct)
        upper = record.baseline_amount * (1 + rules.amount_variance_pct)
        if not (lower <= request.amount <= upper):
            return (
                "Amount outside approved corridor range; "
                f"expected {lower:.2f}-{upper:.2f} {request.currency}."
            )

    if recent_transaction_count >= rules.max_transactions_per_24h:
        return (
            "Velocity limit exceeded; "
            f"max {rules.max_transactions_per_24h} transactions per "
            f"{rules.velocity_window_hours}h for this corridor."
        )

    return None
