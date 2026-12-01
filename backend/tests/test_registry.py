
import sqlite3

import pytest

import app.db.database as database
from app.db.registry import register_unit


@pytest.fixture(autouse=True)
def setup_database(tmp_path, monkeypatch):
    # Give every test its own temporary SQLite database.
    test_db = tmp_path / "test_medsecure.db"

    monkeypatch.setattr(database, "DB_PATH", test_db)
    monkeypatch.setattr(database, "DATA_DIR", tmp_path)

    database.initialize_database()


def test_register_unit_success():
    result = register_unit(
        "TEST-UNIT-001",
        "TEST-PRODUCT",
        "BATCH-001",
        "2028-12-31",
    )

    assert result["unit_id"] == "TEST-UNIT-001"
    assert result["product_id"] == "TEST-PRODUCT"
    assert result["status"] == "MANUFACTURED"


def test_duplicate_unit_id_rejected():
    register_unit(
        "TEST-UNIT-002",
        "TEST-PRODUCT",
        "BATCH-001",
        "2028-12-31",
    )

    with pytest.raises(sqlite3.IntegrityError):
        register_unit(
            "TEST-UNIT-002",
            "TEST-PRODUCT",
            "BATCH-001",
            "2028-12-31",
        )


def test_empty_unit_id_rejected():
    with pytest.raises(ValueError):
        register_unit(
            "",
            "TEST-PRODUCT",
            "BATCH-001",
            "2028-12-31",
        )


def test_invalid_expiry_date_rejected():
    with pytest.raises(ValueError):
        register_unit(
            "TEST-UNIT-004",
            "TEST-PRODUCT",
            "BATCH-001",
            "31-12-2028",
        )
