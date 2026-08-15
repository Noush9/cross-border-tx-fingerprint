from __future__ import annotations

import hashlib


def normalize_account_number(account: str) -> str:
    return account.replace(" ", "").replace("-", "")


def hash_account_number(account: str) -> str:
    normalized = normalize_account_number(account)
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    return digest[:16]


def mask_account_number(account: str) -> str:
    normalized = normalize_account_number(account)
    if len(normalized) <= 4:
        return "****"
    return f"{'*' * (len(normalized) - 4)}{normalized[-4:]}"
