import pytest
from fastapi.testclient import TestClient

from src.accounts import hash_account_number, mask_account_number
from src.api import app, get_database
from src.database import Database
from src.fingerprint import build_display_fields, generate_fingerprint, is_domestic
from src.models import PaymentRail
from src.processor import TransactionProcessor
from src.rules import ReholdRules
from src.store import InMemoryFingerprintStore, SqliteFingerprintStore, TransactionRepository


def test_cross_border_fingerprint_format(make_request):
    request = make_request()
    fingerprint = generate_fingerprint(request)

    assert fingerprint.startswith("TXFP:v1:US:IN:SWIFT:")
    assert len(fingerprint.split(":")[-1]) == 16


def test_domestic_transaction_also_generates_fingerprint(make_request):
    request = make_request(source_country_code="US", destination_country_code="US")

    assert is_domestic(request) is True

    fingerprint = generate_fingerprint(request)
    assert fingerprint.startswith("TXFP:v1:US:US:SWIFT:")


def test_same_corridor_produces_same_fingerprint(make_request):
    first = make_request(amount=100.0)
    second = make_request(amount=250.0, currency="EUR")

    assert generate_fingerprint(first) == generate_fingerprint(second)


def test_different_receiver_produces_different_fingerprint(make_request):
    first = make_request(receiver_id="person-b")
    second = make_request(receiver_id="person-c")

    assert generate_fingerprint(first) != generate_fingerprint(second)


def test_different_account_number_produces_different_fingerprint(make_request):
    first = make_request(receiver_account_number="IN987654321")
    second = make_request(receiver_account_number="IN111222333")

    assert generate_fingerprint(first) != generate_fingerprint(second)


def test_different_payment_rail_produces_different_fingerprint(make_request):
    first = make_request(payment_rail=PaymentRail.SWIFT)
    second = make_request(payment_rail=PaymentRail.WIRE)

    assert generate_fingerprint(first) != generate_fingerprint(second)


def test_account_number_normalization(make_request):
    spaced = make_request(sender_account_number="US 1234-56789")
    plain = make_request(sender_account_number="US123456789")

    assert generate_fingerprint(spaced) == generate_fingerprint(plain)


def test_account_numbers_are_hashed_and_masked(make_request):
    request = make_request(sender_account_number="US123456789")
    fields = build_display_fields(request)

    assert fields["sender_account_hash"] == hash_account_number("US123456789")
    assert fields["sender_account_masked"] == mask_account_number("US123456789")
    assert "US123456789" not in fields.values()


def test_repeat_transaction_held_until_manual_release(make_request):
    store = InMemoryFingerprintStore()
    repository = None
    processor = TransactionProcessor(store=store)

    request = make_request(source_country_code="US", destination_country_code="US")
    first = processor.process(request)
    second = processor.process(request)

    assert first.status.value == "HELD"
    assert second.status.value == "HELD"


def test_manual_release_enables_autopass(make_request):
    database = Database(":memory:")
    store = SqliteFingerprintStore(database)
    repository = TransactionRepository(database)
    processor = TransactionProcessor(store=store, transaction_repository=repository)
    request = make_request(amount=100.0)

    first = processor.process(request)
    processor.release(first.transaction_id, released_by="reviewer-1")
    second = processor.process(request)

    assert first.status.value == "HELD"
    assert second.status.value == "AUTO_PASSED"


def test_amount_rehold_outside_variance(make_request):
    rules = ReholdRules(amount_variance_pct=0.20, max_transactions_per_24h=100)
    database = Database(":memory:")
    store = SqliteFingerprintStore(database)
    repository = TransactionRepository(database)
    processor = TransactionProcessor(
        store=store, transaction_repository=repository, rules=rules
    )

    first = processor.process(make_request(amount=100.0))
    processor.release(first.transaction_id, released_by="reviewer-1")

    within = processor.process(make_request(amount=115.0))
    outside = processor.process(make_request(amount=200.0))

    assert within.status.value == "AUTO_PASSED"
    assert outside.status.value == "HELD"
    assert "Amount outside approved corridor range" in outside.details["reason"]


def test_velocity_rehold(make_request):
    rules = ReholdRules(amount_variance_pct=1.0, max_transactions_per_24h=2)
    database = Database(":memory:")
    store = SqliteFingerprintStore(database)
    repository = TransactionRepository(database)
    processor = TransactionProcessor(
        store=store, transaction_repository=repository, rules=rules
    )
    request = make_request(amount=100.0)

    first = processor.process(request)
    processor.release(first.transaction_id, released_by="reviewer-1")

    second = processor.process(request)
    third = processor.process(request)

    assert second.status.value == "AUTO_PASSED"
    assert third.status.value == "HELD"
    assert "Velocity limit exceeded" in third.details["reason"]


def test_domestic_and_cross_border_corridors_are_independent(make_request):
    processor = TransactionProcessor()
    domestic = make_request(source_country_code="US", destination_country_code="US")
    cross_border = make_request(source_country_code="US", destination_country_code="IN")

    domestic_result = processor.process(domestic)
    cross_border_result = processor.process(cross_border)

    assert domestic_result.fingerprint != cross_border_result.fingerprint
    assert domestic_result.status.value == "HELD"
    assert cross_border_result.status.value == "HELD"


def test_validation_rejects_missing_country_code(make_request):
    with pytest.raises(ValueError):
        make_request(source_country_code="")


def test_sqlite_store_persists_fingerprint(temp_database, make_request):
    store = SqliteFingerprintStore(temp_database)
    repository = TransactionRepository(temp_database)
    processor = TransactionProcessor(store=store, transaction_repository=repository)
    request = make_request()

    first = processor.process(request)
    processor.release(first.transaction_id, released_by="reviewer-1")
    second = processor.process(request)

    record = store.get(first.fingerprint)
    saved = repository.get(first.transaction_id)

    assert first.status.value == "HELD"
    assert second.status.value == "AUTO_PASSED"
    assert record is not None
    assert record.corridor_status.value == "APPROVED"
    assert saved is not None
    assert saved["request"]["sender_account_number"].startswith("*")


def test_api_submit_release_and_autopass(temp_database, make_request):
    app.dependency_overrides[get_database] = lambda: temp_database
    client = TestClient(app)

    payload = make_request().model_dump()
    payload["payment_rail"] = payload["payment_rail"].value

    first = client.post("/api/v1/transactions", json=payload)
    release = client.post(
        f"/api/v1/transactions/{first.json()['transaction_id']}/release",
        json={"released_by": "reviewer-1"},
    )
    second = client.post("/api/v1/transactions", json=payload)

    assert first.status_code == 200
    assert release.status_code == 200
    assert second.status_code == 200
    assert first.json()["status"] == "HELD"
    assert release.json()["status"] == "RELEASED"
    assert second.json()["status"] == "AUTO_PASSED"

    fingerprint = first.json()["fingerprint"]
    lookup = client.get(f"/api/v1/fingerprints/{fingerprint}")
    assert lookup.status_code == 200
    assert lookup.json()["corridor_status"] == "APPROVED"

    app.dependency_overrides.clear()
