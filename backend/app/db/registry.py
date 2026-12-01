
from datetime import datetime, timezone
import sqlite3

from app.db.database import get_connection


def register_unit(
    unit_id: str,
    product_id: str,
    batch_no: str,
    expiry_date: str,
) -> dict:
    """Register one uniquely identified medicine unit."""

    unit_id = unit_id.strip()
    product_id = product_id.strip()
    batch_no = batch_no.strip()
    expiry_date = expiry_date.strip()

    if not all([unit_id, product_id, batch_no, expiry_date]):
        raise ValueError("All medicine unit fields are required")

    try:
        parsed_expiry = datetime.strptime(expiry_date, "%Y-%m-%d")

        # Reject dates that are not in exact YYYY-MM-DD format.
        if parsed_expiry.strftime("%Y-%m-%d") != expiry_date:
            raise ValueError

    except ValueError:
        raise ValueError(
            "Expiry date must be a valid date in YYYY-MM-DD format"
        ) from None

    now = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO units (
                unit_id,
                product_id,
                batch_no,
                expiry_date,
                status,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?, 'MANUFACTURED', ?, ?)
            """,
            (
                unit_id,
                product_id,
                batch_no,
                expiry_date,
                now,
                now,
            ),
        )

        row = connection.execute(
            "SELECT * FROM units WHERE unit_id = ?",
            (unit_id,),
        ).fetchone()

        return dict(row)
