# backend-pg-python/app/routers/bookings.py
import calendar
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import os
from pathlib import Path
import random
import time
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.db.db import get_db
from app.models.models import Booking

router = APIRouter(prefix="/api/booking", tags=["bookings"])

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


class CreateBookingPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    ownerId: str | None = None
    ownerfullname: str | None = None
    owneremail: str | None = None
    tenantId: str | None = None
    tenantfullname: str | None = None
    tenantemail: str | None = None
    houseId: str | None = None
    houseCode: str | None = None
    state: str | None = None
    city: str | None = None
    street: str | None = None
    image: str | None = None
    RentPrice: float | None = 0


def _parse_positive_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        parsed = int(str(value).strip())
        return parsed if parsed > 0 else None
    except (ValueError, TypeError):
        return None


def _parse_decimal(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError):
        return None


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text != "" else None


def _serialize_booking(booking: Booking | None) -> dict[str, Any] | None:
    if booking is None:
        return None
    return {
        "_id": str(booking.id),
        "id": str(booking.id),
        "ownerId": str(booking.owner_id) if booking.owner_id is not None else None,
        "ownerfullname": booking.owner_fullname,
        "owneremail": booking.owner_email,
        "tenantId": str(booking.tenant_id) if booking.tenant_id is not None else None,
        "tenantfullname": booking.tenant_fullname,
        "tenantemail": booking.tenant_email,
        "houseId": str(booking.house_id) if booking.house_id is not None else None,
        "houseCode": booking.house_code,
        "state": booking.state,
        "city": booking.city,
        "street": booking.street,
        "image": booking.image,
        "bookedAt": booking.booked_at.isoformat() if booking.booked_at else None,
        "ownerChecked": booking.owner_checked,
        "approvalStatus": booking.approval_status,
        "leftdays": booking.left_days,
        "ContractInitDay": (
            booking.contract_init_day.isoformat() if booking.contract_init_day else None
        ),
        "notification": booking.notification,
        "RentPrice": float(booking.rent_price) if booking.rent_price is not None else None,
        "initialAmountToPay": (
            float(booking.initial_amount_to_pay)
            if booking.initial_amount_to_pay is not None
            else None
        ),
        "initialAmountToPayStatus": booking.initial_amount_to_pay_status,
        "lastPaymentStatus": booking.last_payment_status,
        "contract": booking.contract,
        "maintenaceRequest": booking.maintenace_request,
        "maintenaceRequestStatus": booking.maintenace_request_status,
        "lastPaymentDate": (
            booking.last_payment_date.isoformat() if booking.last_payment_date else None
        ),
        "stripeSessionId": booking.stripe_session_id,
        "nameplan": booking.nameplan,
        "description": booking.description,
        "trialdays": booking.trialdays,
        "features": booking.features,
        "timedays": booking.timedays,
        "cost": booking.cost,
        "code": booking.code,
        "status": booking.status,
        "createdAt": booking.created_at.isoformat() if booking.created_at else None,
        "updatedAt": booking.updated_at.isoformat() if booking.updated_at else None,
    }


async def _save_upload_file(upload: UploadFile) -> str:
    ext = Path(upload.filename or "").suffix or ".jpg"
    unique_suffix = f"{int(time.time() * 1000)}-{random.randint(0, 999_999_999)}"
    filename = f"house-{unique_suffix}{ext}"
    disk_path = UPLOAD_DIR / filename
    content = await upload.read()
    disk_path.write_bytes(content)
    return os.path.join("uploads", filename)


async def _extract_body_and_file(
    request: Request,
) -> tuple[dict[str, Any], UploadFile | None]:
    content_type = request.headers.get("content-type", "")
    if content_type.startswith("multipart/form-data"):
        form = await request.form()
        data: dict[str, Any] = {}
        uploaded_file: UploadFile | None = None
        for key, value in form.items():
            if key == "image" and hasattr(value, "filename"):
                uploaded_file = value  # type: ignore[assignment]
            elif not hasattr(value, "filename"):
                data[key] = value
        return data, uploaded_file

    try:
        raw = await request.json()
        return (raw if isinstance(raw, dict) else {}), None
    except Exception:
        return {}, None


def _to_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes"}
    return bool(value)


# 1. POST /api/booking/createbooking -> PostCreateBooking
@router.post("/createbooking")
async def post_create_booking(
    payload: CreateBookingPayload, db: Session = Depends(get_db)
):
    now = datetime.now(timezone.utc)

    try:
        new_booking = Booking(
            owner_id=_optional_str(payload.ownerId),
            owner_fullname=_optional_str(payload.ownerfullname),
            owner_email=_optional_str(payload.owneremail),
            tenant_id=_optional_str(payload.tenantId),
            tenant_fullname=_optional_str(payload.tenantfullname),
            tenant_email=_optional_str(payload.tenantemail),
            house_id=_optional_str(payload.houseId),
            house_code=_optional_str(payload.houseCode),
            state=_optional_str(payload.state),
            city=_optional_str(payload.city),
            street=_optional_str(payload.street),
            image=_optional_str(payload.image),
            booked_at=now,
            owner_checked=False,
            approval_status="notApplied",
            left_days=0,
            contract_init_day=now,
            notification="",
            rent_price=_parse_decimal(payload.RentPrice),
            contract=False,
            maintenace_request="",
            maintenace_request_status="None",
            last_payment_date=now,
            created_at=now,
            updated_at=now,
        )

        db.add(new_booking)
        db.commit()
        db.refresh(new_booking)

        return JSONResponse(
            status_code=200,
            content={
                "newBooking": _serialize_booking(new_booking),
                "message": "Booking Created Successfully ..",
            },
        )
    except Exception as exc:
        db.rollback()
        return JSONResponse(
            status_code=500,
            content={"message": f"Error creating Booking: {exc}", "error": str(exc)},
        )


# 2. GET /api/booking/listAllBookingsByTenantId/:tenantId -> GetListAllBookingsByTenantId
@router.get("/listAllBookingsByTenantId/{tenant_id}")
async def get_list_all_bookings_by_tenant_id(
    tenant_id: str, db: Session = Depends(get_db)
):
    try:
        stmt = (
            select(Booking)
            .where(Booking.tenant_id == tenant_id.strip())
            .order_by(desc(Booking.booked_at))
            .limit(12)
        )
        rows = db.scalars(stmt).all()
        bookings = [_serialize_booking(row) for row in rows]

        if len(bookings) == 0:
            return JSONResponse(
                status_code=404,
                content={
                    "message": "No bookings found for this tenant",
                    "total": 0,
                    "Bookings": [],
                },
            )

        return JSONResponse(
            status_code=200,
            content={
                "message": "All Bookings fetched successfully",
                "total": len(bookings),
                "Bookings": bookings,
            },
        )
    except Exception as exc:
        return JSONResponse(
            status_code=401,
            content={
                "message": f"get all Bookings api issue : {exc}",
                "error": str(exc),
            },
        )


# 3. GET /api/booking/listAllBookingsByOwnerId/:ownerId -> GetListAllBookingsByOwnerId
@router.get("/listAllBookingsByOwnerId/{owner_id}")
async def get_list_all_bookings_by_owner_id(
    owner_id: str, db: Session = Depends(get_db)
):
    print("Im at routers-bookings - line 216 - listAllBookingsByOwnerId/:ownerId ", {owner_id})
    try:
        if not owner_id:
            return JSONResponse(
                status_code=401,
                content={"message": "ownerId is required to fetch houses by owner"},
            )

        stmt = (
            select(Booking)
            .where(Booking.owner_id == owner_id.strip())
            .order_by(desc(Booking.booked_at))
            .limit(12)
        )
        rows = db.scalars(stmt).all()
        owner_booking = [_serialize_booking(row) for row in rows]

        print("Im at routers-bookings - line 240 - listAllBookingsByOwnerId/:ownerId - cursor")

        if len(owner_booking) > 0:
            return JSONResponse(
                status_code=200,
                content={
                    "message": "Houses fetched successfully for owner and booked: true",
                    "total": len(owner_booking),
                    "ownerbooking": owner_booking,
                },
            )
        print("Im at bookinds - line 247 - len(owner_booking): ", {len(owner_booking)})
        return JSONResponse(
            status_code=404,
            content={
                "message": "get houses by owner api issue. Database Empty for this ownerId and booked: true",
            },
        )
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={
                "message": f"get houses by owner api issue : {exc}",
                "error": str(exc),
            },
        )


# 4. GET /api/booking/listAllBookingsDocuments -> GetListAllBookings
@router.get("/listAllBookingsDocuments")
async def get_list_all_bookings(db: Session = Depends(get_db)):
    try:
        stmt = select(Booking).order_by(desc(Booking.booked_at)).limit(12)
        rows = db.scalars(stmt).all()
        bookings = [_serialize_booking(row) for row in rows]
        return JSONResponse(
            status_code=200,
            content={"success": True, "data": bookings},
        )
    except Exception as exc:
        return JSONResponse(
            status_code=200,
            content={
                "message": f"get all Bookings api issue : {exc}",
                "error": str(exc),
            },
        )


# 5. DELETE /api/booking/delete-Booking/:id -> GetDeleteBookingCtrl
@router.delete("/delete-Booking/{booking_id}")
async def delete_booking(booking_id: str, db: Session = Depends(get_db)):
    parsed_id = _parse_positive_int(booking_id)
    if parsed_id is None:
        return JSONResponse(status_code=400, content={"message": "Invalid booking id"})

    try:
        booking = db.get(Booking, parsed_id)
        if booking is not None:
            db.delete(booking)
            db.commit()
        return JSONResponse(
            status_code=200,
            content={"message": "Booking Deleted Successfully"},
        )
    except Exception as exc:
        db.rollback()
        return JSONResponse(
            status_code=200,
            content={
                "message": f"delete Booking api issue : {exc}",
                "error": str(exc),
            },
        )


# 6. PUT /api/booking/update-Booking/:id -> PutUpdateBookingCtrl
@router.put("/update-Booking/{booking_id}")
async def put_update_booking(
    booking_id: str, request: Request, db: Session = Depends(get_db)
):
    parsed_id = _parse_positive_int(booking_id)
    if parsed_id is None:
        return JSONResponse(status_code=400, content={"message": "Invalid booking id"})

    body, file = await _extract_body_and_file(request)
    now = datetime.now(timezone.utc)

    saved_path: str | None = None
    if file is not None and file.filename:
        saved_path = await _save_upload_file(file)

    try:
        booking = db.get(Booking, parsed_id)
        if booking is None:
            return JSONResponse(
                status_code=200,
                content={"message": "Booking Not updated successfully"},
            )

        booking.nameplan = _optional_str(body.get("nameplan"))
        booking.description = _optional_str(body.get("description"))
        booking.trialdays = _optional_str(body.get("trialdays"))
        booking.features = _optional_str(body.get("features"))
        booking.timedays = _optional_str(body.get("timedays"))
        booking.cost = _optional_str(body.get("cost"))
        booking.code = _optional_str(body.get("code"))
        booking.status = _optional_str(body.get("status"))
        booking.created_at = now
        booking.updated_at = now
        booking.image = saved_path

        db.commit()
        db.refresh(booking)

        return JSONResponse(
            status_code=200,
            content={
                "message": "Booking updated successfully",
                "updatedBooking": _serialize_booking(booking),
            },
        )
    except Exception as exc:
        db.rollback()
        return JSONResponse(
            status_code=500,
            content={"message": f"Error updating Booking: {exc}"},
        )


# 7. GET /api/booking/get-single-Booking/:id -> GetSingleBookingCtrl
@router.get("/get-single-Booking/{booking_id}")
async def get_single_booking(booking_id: str, db: Session = Depends(get_db)):
    parsed_id = _parse_positive_int(booking_id)
    if parsed_id is None:
        return JSONResponse(status_code=400, content={"message": "Invalid booking id"})

    try:
        booking = db.get(Booking, parsed_id)
        return JSONResponse(
            status_code=200,
            content={
                "message": "Single Booking Fetched Successfully",
                "Booking": _serialize_booking(booking),
            },
        )
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={
                "message": f"get single Booking api issue : {exc}",
                "error": str(exc),
            },
        )


# 8. PUT /api/booking/updateBookinghousechecked/:id -> PutUpdateBookingHouseCheckedCtrl
@router.put("/updateBookinghousechecked/{booking_id}")
async def put_update_booking_house_checked(
    booking_id: str, request: Request, db: Session = Depends(get_db)
):
    parsed_id = _parse_positive_int(booking_id)
    if parsed_id is None:
        return JSONResponse(status_code=400, content={"message": "Invalid booking id"})

    body, _file = await _extract_body_and_file(request)

    monthly_price = float(body.get("RentPrice") or 0)

    today = datetime.now()
    current_day = today.day
    current_year = today.year
    current_month = today.month

    total_days_in_month = calendar.monthrange(current_year, current_month)[1]
    daily_rate = monthly_price / total_days_in_month
    days_left_in_month = (total_days_in_month - current_day) + 1
    initial_amount_to_pay = round(daily_rate * days_left_in_month, 2)

    try:
        booking = db.get(Booking, parsed_id)
        if booking is None:
            return JSONResponse(
                status_code=401,
                content={"message": "Booking Not updated successfully"},
            )

        booking.owner_checked = _to_bool(body.get("ownerChecked"))
        booking.approval_status = _optional_str(body.get("approvalStatus"))
        booking.left_days = days_left_in_month
        booking.initial_amount_to_pay = Decimal(str(initial_amount_to_pay))
        booking.initial_amount_to_pay_status = "Not Paid"
        booking.contract = True
        booking.updated_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(booking)

        return JSONResponse(
            status_code=200,
            content={
                "message": "Booking updated successfully",
                "updatedHousebookedownerChecked": _serialize_booking(booking),
            },
        )
    except Exception as exc:
        db.rollback()
        return JSONResponse(
            status_code=500,
            content={"message": f"Error updating House: {exc}"},
        )


# 9. PUT /api/booking/bookinghousecreatemaintreq/:id -> PutbookinghousecreatemaintreqCtrl
@router.put("/bookinghousecreatemaintreq/{house_id}")
async def put_booking_house_create_maint_req(
    house_id: str, request: Request, db: Session = Depends(get_db)
):
    cleaned_house_id = house_id.strip()
    if not cleaned_house_id:
        return JSONResponse(status_code=400, content={"message": "Invalid house id"})

    body, _file = await _extract_body_and_file(request)

    try:
        parsed_id = _parse_positive_int(cleaned_house_id)
        candidates = (
            [cleaned_house_id, str(parsed_id)]
            if parsed_id is not None
            else [cleaned_house_id]
        )

        stmt = select(Booking).where(Booking.house_id.in_(candidates))
        booking = db.scalars(stmt).first()
        if booking is None:
            return JSONResponse(
                status_code=401,
                content={"message": "Booking Not updated successfully"},
            )

        booking.maintenace_request = _optional_str(body.get("maintenaceRequest"))
        booking.updated_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(booking)

        return JSONResponse(
            status_code=200,
            content={
                "message": "Booking updated successfully",
                "maintenaceRequestUpdated": _serialize_booking(booking),
            },
        )
    except Exception as exc:
        db.rollback()
        return JSONResponse(
            status_code=500,
            content={"message": f"Error updating House: {exc}"},
        )


# 10. PUT /api/booking/bookingupdatemaintreq/:id -> PutbookingupdatemaintreqCtrl
@router.put("/bookingupdatemaintreq/{booking_id}")
async def put_booking_update_maint_req(
    booking_id: str, request: Request, db: Session = Depends(get_db)
):
    cleaned_booking_id = booking_id.strip()
    if not cleaned_booking_id:
        return JSONResponse(status_code=400, content={"message": "Invalid booking id"})

    body, _file = await _extract_body_and_file(request)

    try:
        try:
            parsed_booking_id = UUID(cleaned_booking_id)
        except ValueError:
            return JSONResponse(
                status_code=400, content={"message": "Invalid booking id"}
            )

        stmt = select(Booking).where(Booking.id == parsed_booking_id)
        booking = db.scalars(stmt).first()

        if booking is None:
            return JSONResponse(
                status_code=404,
                content={"message": "Booking not found"},
            )

        if "maintenaceRequest" in body:
            booking.maintenace_request = _optional_str(body["maintenaceRequest"])
        if "approvalStatus" in body:
            booking.maintenace_request_status = _optional_str(body["approvalStatus"])
        elif "maintenaceRequestStatus" in body:
            booking.maintenace_request_status = _optional_str(
                body["maintenaceRequestStatus"]
            )
        booking.updated_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(booking)

        return JSONResponse(
            status_code=200,
            content={
                "message": "Booking updated successfully",
                "maintenaceRequestUpdated": _serialize_booking(booking),
            },
        )
    except Exception as exc:
        db.rollback()
        return JSONResponse(
            status_code=500,
            content={"message": f"Error updating Booking: {exc}"},
        )