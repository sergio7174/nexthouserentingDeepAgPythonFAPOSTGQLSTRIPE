# backend-pg-python/app/routers/payments.py
import os
from typing import Any

from dotenv import load_dotenv
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import cast, desc, or_, select, String
from sqlalchemy.orm import Session
import stripe

from app.db.db import get_db
from app.models.models import Booking, House

load_dotenv()

router = APIRouter(prefix="/api/payments", tags=["payments"])

STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY", "").strip()
CLIENT_URL = os.getenv("CLIENT_URL", "http://localhost:3000").rstrip("/")

if STRIPE_SECRET_KEY:
    stripe.api_key = STRIPE_SECRET_KEY


class CreateCheckoutSessionPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    bookingId: str | None = None


def _parse_positive_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        parsed = int(str(value).strip())
        return parsed if parsed > 0 else None
    except (ValueError, TypeError):
        return None


@router.post("/create-checkout-session")
async def create_checkout_session(
    payload: CreateCheckoutSessionPayload, db: Session = Depends(get_db)
):
    try:
        if not STRIPE_SECRET_KEY:
            return JSONResponse(
                status_code=500,
                content={"message": "STRIPE_SECRET_KEY is not configured"},
            )

        booking_id_raw = payload.bookingId
        if booking_id_raw is None or str(booking_id_raw).strip() == "":
            return JSONResponse(
                status_code=400,
                content={"message": "bookingId is required"},
            )

        booking_id_str = str(booking_id_raw).strip()
        stmt = (
            select(Booking)
            .where(Booking.tenant_id == booking_id_str)
            .order_by(desc(Booking.booked_at))
            .limit(50)
        )
        bookings = db.scalars(stmt).all()

        # Fallback: if no booking matches tenantId, check if bookingId is a booking primary key
        if not bookings:
            parsed_booking_id = _parse_positive_int(booking_id_str)
            if parsed_booking_id is not None:
                by_id = db.get(Booking, parsed_booking_id)
                if by_id is not None:
                    bookings = [by_id]

        if not bookings:
            return JSONResponse(
                status_code=404,
                content={"message": "Booking not found"},
            )

        target_booking = bookings[0]
        house_id_str = (
            str(target_booking.house_id) if target_booking.house_id is not None else None
        )

        house: House | None = None
        if house_id_str:
            parsed_house_id = _parse_positive_int(house_id_str)
            if parsed_house_id is not None:
                house = db.get(House, parsed_house_id)
            if house is None:
                house_stmt = select(House).where(
                    or_(
                        House.house_code == house_id_str,
                        cast(House.id, String) == house_id_str,
                    )
                )
                house = db.scalars(house_stmt).first()

        nightly_rate = (
            (house.rent_price if house and house.rent_price is not None else None)
            or target_booking.rent_price
            or target_booking.initial_amount_to_pay
            or 100
        )
        unit_amount_cents = int(round(float(nightly_rate) * 100))

        house_label = (
            (house.house_code if house and house.house_code else None)
            or target_booking.house_code
            or house_id_str
            or str(target_booking.id)
        )
        booking_id_out = str(target_booking.id)

        session = stripe.checkout.Session.create(
            mode="payment",
            line_items=[
                {
                    "price_data": {
                        "currency": "usd",
                        "product_data": {
                            "name": f"House Booking ({house_label})",
                        },
                        "unit_amount": unit_amount_cents,
                    },
                    "quantity": 1,
                }
            ],
            metadata={
                "bookingId": booking_id_out,
            },
            success_url=f"{CLIENT_URL}/booking/success?session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=f"{CLIENT_URL}/booking/cancel?booking_id={booking_id_out}",
        )

        target_booking.stripe_session_id = session.id
        db.commit()

        return JSONResponse(
            status_code=200,
            content={"url": session.url, "sessionId": session.id},
        )
    except Exception as exc:
        db.rollback()
        print(f"Stripe checkout error: {exc}")
        return JSONResponse(
            status_code=500,
            content={"message": "Failed to create checkout session"},
        )