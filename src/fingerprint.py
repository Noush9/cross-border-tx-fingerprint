from __future__ import annotations

import hashlib
import json
from typing import Any

from .accounts import hash_account_number, mask_account_number
from .models import TransactionRequest

FINGERPRINT_VERSION = "v1"

MANDATORY_FINGERPRINT_FIELDS = (
    "sender_id",
    "receiver_id",
    "source_country_code",
    "destination_country_code",
    "sender_account_hash",
    "receiver_account_hash",
    "payment_rail",
)


def is_domestic(request: TransactionRequest) -> bool:
    return request.source_country_code == request.destination_country_code


def _normalize(value: str) -> str:
    return value.strip().upper()


def build_fingerprint_payload(request: TransactionRequest) -> dict[str, str]:
    return {
        "sender_id": _normalize(request.sender_id),
        "receiver_id": _normalize(request.receiver_id),
        "source_country_code": _normalize(request.source_country_code),
        "destination_country_code": _normalize(request.destination_country_code),
        "sender_account_hash": hash_account_number(request.sender_account_number),
        "receiver_account_hash": hash_account_number(request.receiver_account_number),
        "payment_rail": request.payment_rail.value,
    }


def build_display_fields(request: TransactionRequest) -> dict[str, str]:
    payload = build_fingerprint_payload(request)
    return {
        **payload,
        "sender_account_masked": mask_account_number(request.sender_account_number),
        "receiver_account_masked": mask_account_number(request.receiver_account_number),
    }


def generate_fingerprint(request: TransactionRequest) -> str:
    """
    Generate a deterministic fingerprint for any transaction.

    Account numbers are hashed before fingerprinting; masked values are used
    only for display metadata.
    """
    payload = build_fingerprint_payload(request)
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    return (
        f"TXFP:{FINGERPRINT_VERSION}:"
        f"{payload['source_country_code']}:"
        f"{payload['destination_country_code']}:"
        f"{payload['payment_rail']}:"
        f"{digest[:16]}"
    )


def fingerprint_metadata(request: TransactionRequest) -> dict[str, Any]:
    display_fields = build_display_fields(request)
    domestic = is_domestic(request)

    return {
        "mandatory_fields": display_fields,
        "is_domestic": domestic,
        "transaction_type": "domestic" if domestic else "cross_border",
    }
