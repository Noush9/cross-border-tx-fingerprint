from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PaymentRail(str, Enum):
    ACH = "ACH"
    WIRE = "WIRE"
    SWIFT = "SWIFT"
    SEPA = "SEPA"
    UPI = "UPI"
    RTP = "RTP"
    CARD = "CARD"


class TransactionStatus(str, Enum):
    HELD = "HELD"
    AUTO_PASSED = "AUTO_PASSED"


class TransactionRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    sender_id: str
    receiver_id: str
    source_country_code: str
    destination_country_code: str
    sender_account_number: str
    receiver_account_number: str
    payment_rail: PaymentRail
    amount: float = Field(gt=0)
    currency: str

    @field_validator("sender_id", "receiver_id")
    @classmethod
    def require_non_empty_id(cls, value: str) -> str:
        if not value:
            raise ValueError("field is required")
        return value

    @field_validator("sender_account_number", "receiver_account_number")
    @classmethod
    def normalize_account_number(cls, value: str) -> str:
        if not value:
            raise ValueError("field is required")
        return value.replace(" ", "").replace("-", "")

    @field_validator("source_country_code", "destination_country_code", "currency")
    @classmethod
    def normalize_upper(cls, value: str) -> str:
        if not value:
            raise ValueError("field is required")
        return value.upper()


class TransactionResult(BaseModel):
    transaction_id: str
    fingerprint: str
    status: TransactionStatus
    is_domestic: bool
    details: dict[str, Any]
