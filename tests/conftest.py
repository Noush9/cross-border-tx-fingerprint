import pytest

from src.database import Database
from src.models import PaymentRail, TransactionRequest
from src.processor import TransactionProcessor
from src.store import InMemoryFingerprintStore, SqliteFingerprintStore, TransactionRepository


@pytest.fixture
def temp_database(tmp_path):
    database = Database(tmp_path / "test.db")
    yield database
    database.close()


@pytest.fixture
def make_request():
    def _make_request(**overrides):
        defaults = {
            "sender_id": "person-a",
            "receiver_id": "person-b",
            "source_country_code": "US",
            "destination_country_code": "IN",
            "sender_account_number": "US123456789",
            "receiver_account_number": "IN987654321",
            "payment_rail": PaymentRail.SWIFT,
            "amount": 100.0,
            "currency": "USD",
        }
        defaults.update(overrides)
        return TransactionRequest(**defaults)

    return _make_request
