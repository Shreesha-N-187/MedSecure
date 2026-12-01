import sqlite3

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.db.database import get_connection, initialize_database
from app.db.registry import register_unit


app = FastAPI(
    title="MedSecure API",
    description="Anti-counterfeit pharmaceutical verification backend",
    version="1.0.0",
)


@app.on_event("startup")
def startup():
    initialize_database()


class UnitRegistration(BaseModel):
    unit_id: str = Field(min_length=1, max_length=100)
    product_id: str = Field(min_length=1, max_length=100)
    batch_no: str = Field(min_length=1, max_length=100)
    expiry_date: str = Field(min_length=10, max_length=10)


@app.get("/")
def home():
    return {"message": "MedSecure backend is running"}


@app.post("/units", status_code=201)
@app.post("/units", status_code=201)
def create_unit(unit: UnitRegistration):
    try:
        result = register_unit(
            unit_id=unit.unit_id,
            product_id=unit.product_id,
            batch_no=unit.batch_no,
            expiry_date=unit.expiry_date,
        )

        return {
            "message": "Medicine unit registered successfully",
            "unit": result,
        }

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="This medicine unit ID already exists",
        )
@app.get("/units/{unit_id}")
def get_unit(unit_id: str):
    with get_connection() as connection:
        unit = connection.execute(
            "SELECT * FROM units WHERE unit_id = ?",
            (unit_id,),
        ).fetchone()

    if unit is None:
        raise HTTPException(
            status_code=404,
            detail="Medicine unit not found",
        )

    return {
        "unit": dict(unit)
    }