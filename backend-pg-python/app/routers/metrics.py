# backend-pg-python/app/routers/metrics.py
from datetime import datetime
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.db.db import get_db
from app.models.models import Booking, House, User

router = APIRouter(prefix="/api/metrics", tags=["metrics"])


def _serialize_house(house: House | None) -> dict[str, Any] | None:
    if house is None:
        return None
    return {
        "_id": str(house.id),
        "id": house.id,
        "houseCode": house.house_code,
        "RentPrice": float(house.rent_price) if house.rent_price is not None else None,
        "createdAt": house.created_at.isoformat() if house.created_at else None,
        "updatedAt": house.updated_at.isoformat() if house.updated_at else None,
    }


def _serialize_booking(booking: Booking | None) -> dict[str, Any] | None:
    if booking is None:
        return None
    return {
        "_id": str(booking.id),
        "id": str(booking.id),
        "tenantId": str(booking.tenant_id) if booking.tenant_id is not None else None,
        "houseId": str(booking.house_id) if booking.house_id is not None else None,
        "houseCode": booking.house_code,
        "RentPrice": float(booking.rent_price) if booking.rent_price is not None else None,
        "initialAmountToPay": (
            float(booking.initial_amount_to_pay)
            if booking.initial_amount_to_pay is not None
            else None
        ),
        "initialAmountToPayStatus": booking.initial_amount_to_pay_status,
        "lastPaymentStatus": booking.last_payment_status,
        "contract": booking.contract,
        "maintenaceRequestStatus": booking.maintenace_request_status,
        "stripeSessionId": booking.stripe_session_id,
        "bookedAt": booking.booked_at.isoformat() if booking.booked_at else None,
        "updatedAt": booking.updated_at.isoformat() if booking.updated_at else None,
    }


# 1. GET /api/metrics/ -> getDashboardStats
@router.get("/")
async def get_dashboard_stats(db: Session = Depends(get_db)):
    try:
        role_stmt = (
            select(User.role, func.count(User.id))
            .where(User.role.in_(["Admin", "Owner", "Tenant"]))
            .group_by(User.role)
        )
        role_rows = db.execute(role_stmt).all()

        stats: dict[str, Any] = {
            "tenants": 0,
            "admins": 0,
            "owners": 0,
            "activeContracts": 0,
            "incomingFunds": 0,
            "maintenanceRequests": 0,
            "activeUsersCount": 0,
        }

        for role_name, count_val in role_rows:
            count_int = int(count_val or 0)
            stats["activeUsersCount"] += count_int
            if role_name == "Tenant":
                stats["tenants"] = count_int
            elif role_name == "Admin":
                stats["admins"] = count_int
            elif role_name == "Owner":
                stats["owners"] = count_int

        contracts_stmt = select(func.count(Booking.id)).where(
            Booking.approval_status != "notApplied"
        )
        stats["activeContracts"] = int(db.scalar(contracts_stmt) or 0)

        funds_stmt = select(func.coalesce(func.sum(Booking.rent_price), 0)).where(
            Booking.last_payment_status == "Completed"
        )
        total_funds_raw = db.scalar(funds_stmt)
        if isinstance(total_funds_raw, Decimal):
            stats["incomingFunds"] = float(total_funds_raw)
        else:
            stats["incomingFunds"] = total_funds_raw or 0

        maint_stmt = select(func.count(Booking.id)).where(
            Booking.maintenace_request_status.in_(["Pending", "In Progress"])
        )
        stats["maintenanceRequests"] = int(db.scalar(maint_stmt) or 0)

        return JSONResponse(
            status_code=200,
            content={"success": True, "data": stats},
        )
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "message": "Error fetching dashboard data",
                "error": str(exc),
            },
        )


# 2. GET /api/metrics/latest-created -> getLatestCreatedHouses
@router.get("/latest-created")
async def get_latest_created_houses(db: Session = Depends(get_db)):
    try:
        stmt = select(House).order_by(desc(House.created_at)).limit(12)
        rows = db.scalars(stmt).all()
        latest_houses = [_serialize_house(row) for row in rows]
        return JSONResponse(
            status_code=200,
            content={"success": True, "data": latest_houses},
        )
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "message": "Error fetching latest created houses",
                "error": str(exc),
            },
        )


# 3. GET /api/metrics/latest-booked -> getLatestBookedHouses
@router.get("/latest-booked")
async def get_latest_booked_houses(db: Session = Depends(get_db)):
    try:
        stmt = select(Booking).order_by(desc(Booking.booked_at)).limit(12)
        rows = db.scalars(stmt).all()
        latest_bookings = [_serialize_booking(row) for row in rows]
        return JSONResponse(
            status_code=200,
            content={"success": True, "data": latest_bookings},
        )
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "message": "Error fetching latest booked houses",
                "error": str(exc),
            },
        )


# 4. GET /api/metrics/latest-maintenance -> getLatestMaintenanceRequests
@router.get("/latest-maintenance")
async def get_latest_maintenance_requests(db: Session = Depends(get_db)):
    try:
        stmt = (
            select(Booking)
            .where(Booking.maintenace_request_status != "None")
            .order_by(desc(Booking.booked_at))
            .limit(12)
        )
        rows = db.scalars(stmt).all()
        latest_requests = [_serialize_booking(row) for row in rows]
        return JSONResponse(
            status_code=200,
            content={"success": True, "data": latest_requests},
        )
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "message": "Error fetching maintenance requests",
                "error": str(exc),
            },
        )


# 5. GET /api/metrics/all-maintenance-request -> getallMaintenanceRequests
@router.get("/all-maintenance-request")
async def get_all_maintenance_requests(db: Session = Depends(get_db)):
    try:
        stmt = (
            select(Booking)
            .where(Booking.maintenace_request_status != "None")
            .order_by(desc(Booking.booked_at))
            .limit(1000)
        )
        rows = db.scalars(stmt).all()
        all_requests = [_serialize_booking(row) for row in rows]
        return JSONResponse(
            status_code=200,
            content={"success": True, "data": all_requests},
        )
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "message": "Error fetching maintenance requests",
                "error": str(exc),
            },
        )