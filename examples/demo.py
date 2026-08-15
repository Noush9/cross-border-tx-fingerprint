"""Run this demo from the project root:

    python examples/demo.py
"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.database import Database
from src.models import PaymentRail, TransactionRequest
from src.processor import TransactionProcessor
from src.store import SqliteFingerprintStore, TransactionRepository


def main() -> None:
    database = Database(":memory:")
    processor = TransactionProcessor(
        store=SqliteFingerprintStore(database),
        transaction_repository=TransactionRepository(database),
    )

    request = TransactionRequest(
        sender_id="person-a",
        receiver_id="person-b",
        source_country_code="US",
        destination_country_code="US",
        sender_account_number="US123456789",
        receiver_account_number="US987654321",
        payment_rail=PaymentRail.ACH,
        amount=500.00,
        currency="USD",
    )

    first = processor.process(request)
    second = processor.process(request)
    release = processor.release(first.transaction_id, released_by="demo-reviewer")
    third = processor.process(request)
    large_amount = processor.process(
        TransactionRequest(**{**request.model_dump(), "amount": 900.0})
    )

    print("1) First transaction:")
    print(f"   status      = {first.status.value}")
    print(f"   fingerprint = {first.fingerprint}")
    print(f"   masked acct = {first.details['mandatory_fields']['sender_account_masked']}")
    print()
    print("2) Repeat before release:")
    print(f"   status      = {second.status.value}")
    print()
    print("3) After manual release:")
    print(f"   status      = {release.status.value}")
    print(f"   corridor    = {release.corridor_status.value}")
    print()
    print("4) Repeat after release:")
    print(f"   status      = {third.status.value}")
    print()
    print("5) Large amount re-hold:")
    print(f"   status      = {large_amount.status.value}")
    print(f"   reason      = {large_amount.details['reason']}")


if __name__ == "__main__":
    main()
