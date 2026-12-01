
import sqlite3
from io import BytesIO
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.api.custody import router as custody_router
from app.api.incidents import router as incidents_router
from app.api.scans import router as scans_router
from app.api.recalls import router as recalls_router

from app.core.medicine_signing import create_signed_medicine_payload
from app.core.payload import MedicinePayload
from app.core.qr_generator import create_qr_image
from app.core.qr_decoder import decode_qr_image
from app.core.qr_verification import verify_qr_payload
from app.core.scanner_response import build_scanner_response

from app.db.database import get_connection, initialize_database
from app.db.registry import register_unit
from app.db.scans import record_scan
from app.db.incidents import create_or_reuse_scan_incident


ISSUER_KEY_ID = "medsecure-dev-1"


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_database()
    yield


app = FastAPI(
    title="MedSecure API",
    description="Anti-counterfeit pharmaceutical verification backend",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(custody_router)
app.include_router(incidents_router)
app.include_router(scans_router)
app.include_router(recalls_router)


class UnitRegistration(BaseModel):
    unit_id: str = Field(min_length=1, max_length=100)
    product_id: str = Field(min_length=1, max_length=100)
    batch_no: str = Field(min_length=1, max_length=100)
    expiry_date: str = Field(min_length=10, max_length=10)


@app.get("/")
def home():
    return {"message": "MedSecure backend is running"}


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

    return {"unit": dict(unit)}


@app.post("/units/{unit_id}/qr")
def generate_unit_qr(unit_id: str):
    # Retrieve the registered medicine unit.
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

    unit = dict(unit)

    # Build the standardized medicine payload.
    try:
        medicine = MedicinePayload(
            issuer_key_id=ISSUER_KEY_ID,
            unit_id=unit["unit_id"],
            product_id=unit["product_id"],
            batch_no=unit["batch_no"],
            expiry=unit["expiry_date"],
        )

        # Digitally sign the payload.
        signed_payload = create_signed_medicine_payload(medicine)

        # Generate the QR image.
        qr_image = create_qr_image(signed_payload)

        image_buffer = BytesIO()
        qr_image.save(image_buffer, format="PNG")
        image_buffer.seek(0)

        return Response(
            content=image_buffer.getvalue(),
            media_type="image/png",
            headers={
                "Content-Disposition": (
                    f'inline; filename="{unit_id}.png"'
                )
            },
        )

    except RuntimeError:
        raise HTTPException(
            status_code=503,
            detail="Signing service is not configured",
        )


@app.post("/verify/qr")
async def verify_qr(file: UploadFile = File(...)):
    max_file_size = 5 * 1024 * 1024

    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(
            status_code=400,
            detail="Please upload an image file",
        )

    try:
        image_bytes = await file.read(max_file_size + 1)

        if len(image_bytes) > max_file_size:
            raise HTTPException(
                status_code=413,
                detail="Image file is too large. Maximum size is 5 MB",
            )

        # Decode QR image.
        payload = decode_qr_image(image_bytes)

        # Verify signature, issuer, registry and batch recall.
        result = verify_qr_payload(payload)

        # Automatically create or reuse suspicious scan incidents.
        create_or_reuse_scan_incident(
            verification_result=result,
            signed_payload=payload,
        )

        # Record every successfully decoded QR scan.
        record_scan(
            scan_result=result["result"],
            signature_valid=result.get("signature_valid"),
            online_status="ONLINE",
            unit_id=result.get("unit_id"),
        )

        # Build the frontend scanner response using actual
        # registry and custody records.
        scanner_response = build_scanner_response(result)

        # Preserve existing verification fields and add
        # the scanner UI contract.
        return {
            **result,
            **scanner_response,
        }

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    finally:
        await file.close()
