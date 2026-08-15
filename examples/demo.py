"""Run this demo from the project root:

    python examples/demo.py
"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.models import PaymentRail, TransactionRequest
from src.processor import TransactionProcessor


def main() -> None:
    processor = TransactionProcessor()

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

    print("First transaction:")
    print(f"  status      = {first.status.value}")
    print(f"  fingerprint = {first.fingerprint}")
    print()
    print("Second transaction (same corridor):")
    print(f"  status      = {second.status.value}")
    print(f"  fingerprint = {second.fingerprint}")


if __name__ == "__main__":
    main()
