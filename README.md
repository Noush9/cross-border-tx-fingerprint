# Cross-Border Transaction Fingerprint Service

Generates deterministic fingerprints for domestic and cross-border transactions. Repeat sender-receiver corridors autopass without being held.

## Features

- Fingerprint generation for every transaction (domestic and cross-border)
- Corridor fields: sender/receiver IDs, country codes, account numbers, payment rail
- First transaction for a corridor is **HELD**; repeats **AUTO_PASSED**
- FastAPI REST API with SQLite persistence

## Quick start

```bash
pip install -r requirements.txt
python main.py
```

API docs: http://localhost:8000/docs

## Demo

```bash
python examples/demo.py
```

## API

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Health check |
| POST | `/api/v1/transactions` | Submit a transaction |
| GET | `/api/v1/transactions/{id}` | Get transaction by ID |
| GET | `/api/v1/fingerprints/{fingerprint}` | Get fingerprint record |

### Example request

```json
{
  "sender_id": "person-a",
  "receiver_id": "person-b",
  "source_country_code": "US",
  "destination_country_code": "US",
  "sender_account_number": "US123456789",
  "receiver_account_number": "US987654321",
  "payment_rail": "ACH",
  "amount": 500.0,
  "currency": "USD"
}
```

## Fingerprint format

```
TXFP:v1:{source_country}:{dest_country}:{payment_rail}:{16-char-hash}
```

Example: `TXFP:v1:US:US:ACH:6004480045c73a38`

## Tests

```bash
python -m pytest
```

## Environment

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_PATH` | `data/transactions.db` | SQLite database file path |
