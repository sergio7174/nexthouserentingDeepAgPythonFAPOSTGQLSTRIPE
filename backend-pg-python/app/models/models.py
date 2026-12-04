# backend-pg-python/app/models/models.py
from datetime import datetime
from decimal import Decimal
import uuid
from uuid import UUID

from sqlalchemy import Boolean, DateTime, Integer, Numeric, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, index=True, default=uuid.uuid4
    )
    full_name: Mapped[str | None] = mapped_column("fullname", String(180), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)
    password: Mapped[str | None] = mapped_column("password_hash", String(255), nullable=True)
    phone_number: Mapped[str | None] = mapped_column("phone", String(60), nullable=True)
    role: Mapped[str | None] = mapped_column(String(60), nullable=True)
    image: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        "created_at", DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    @property
    def uemail(self) -> str | None:
        return self.email

    @uemail.setter
    def uemail(self, value: str | None) -> None:
        if value is not None:
            self.email = value

    @property
    def ide(self) -> str | None:
        return None

    @ide.setter
    def ide(self, value: str | None) -> None:
        pass

    @property
    def updated_at(self) -> datetime:
        return self.created_at

    @updated_at.setter
    def updated_at(self, value: datetime) -> None:
        pass


class House(Base):
    __tablename__ = "houses"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, index=True, default=uuid.uuid4)
    house_code: Mapped[str | None] = mapped_column(
        "house_code", String(120), unique=True, index=True, nullable=True
    )
    owner_id: Mapped[UUID | None] = mapped_column("owner_id", Uuid(as_uuid=True), index=True, nullable=True)
    owner_fullname: Mapped[str | None] = mapped_column("owner_fullname", String(180), nullable=True)
    owner_email: Mapped[str | None] = mapped_column("owner_email", String(255), nullable=True)
    state: Mapped[str | None] = mapped_column(String(120), nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), index=True, nullable=True)
    street: Mapped[str | None] = mapped_column(String(255), nullable=True)
    rent_price: Mapped[Decimal | None] = mapped_column("rent_price", Numeric(10, 2), nullable=True)
    image: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        "created_at", DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    @property
    def description(self) -> str | None:
        return None

    @description.setter
    def description(self, value: str | None) -> None:
        pass

    @property
    def booked(self) -> bool:
        return False

    @booked.setter
    def booked(self, value: bool) -> None:
        pass

    @property
    def pincode(self) -> str | None:
        return None

    @pincode.setter
    def pincode(self, value: str | None) -> None:
        pass

    @property
    def landmark(self) -> str | None:
        return None

    @landmark.setter
    def landmark(self, value: str | None) -> None:
        pass

    @property
    def total_rooms(self) -> str | None:
        return None

    @total_rooms.setter
    def total_rooms(self, value: str | None) -> None:
        pass

    @property
    def legal_documents(self) -> str | None:
        return None

    @legal_documents.setter
    def legal_documents(self, value: str | None) -> None:
        pass

    @property
    def updated_at(self) -> datetime:
        return self.created_at

    @updated_at.setter
    def updated_at(self, value: datetime) -> None:
        pass


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, index=True, default=uuid.uuid4)
    owner_id: Mapped[UUID | None] = mapped_column("owner_id", Uuid(as_uuid=True), index=True, nullable=True)
    tenant_id: Mapped[UUID | None] = mapped_column("tenant_id", Uuid(as_uuid=True), index=True, nullable=True)
    house_id: Mapped[UUID | None] = mapped_column("house_id", Uuid(as_uuid=True), index=True, nullable=True)
    house_code: Mapped[str | None] = mapped_column("house_code", String(120), nullable=True)
    state: Mapped[str | None] = mapped_column(String(120), nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    street: Mapped[str | None] = mapped_column(String(255), nullable=True)
    image: Mapped[str | None] = mapped_column(String(500), nullable=True)
    booked_at: Mapped[datetime] = mapped_column(
        "booked_at", DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    owner_checked: Mapped[bool] = mapped_column("owner_checked", Boolean, default=False, nullable=False)
    approval_status: Mapped[str | None] = mapped_column(
        "approval_status", String(60), default="notApplied", nullable=True
    )
    left_days: Mapped[int] = mapped_column("left_days", Integer, default=0, nullable=False)
    contract_init_day: Mapped[datetime] = mapped_column(
        "contract_init_day", DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    notification: Mapped[str | None] = mapped_column(Text, default="", nullable=True)
    rent_price: Mapped[Decimal | None] = mapped_column("rent_price", Numeric(10, 2), nullable=True)
    initial_amount_to_pay: Mapped[Decimal | None] = mapped_column(
        "initial_amount_to_pay", Numeric(10, 2), nullable=True
    )
    last_payment_status: Mapped[str | None] = mapped_column(
        "last_payment_status", String(60), nullable=True
    )
    maintenace_request: Mapped[str | None] = mapped_column(
        "maintenace_request", Text, default="", nullable=True
    )
    maintenace_request_status: Mapped[str | None] = mapped_column(
        "maintenace_request_status", String(60), default="None", nullable=True
    )
    last_payment_date: Mapped[datetime] = mapped_column(
        "last_payment_date", DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    stripe_session_id: Mapped[str | None] = mapped_column(
        "stripe_session_id", String(255), nullable=True
    )

    @property
    def owner_fullname(self) -> str | None:
        return None

    @owner_fullname.setter
    def owner_fullname(self, value: str | None) -> None:
        pass

    @property
    def owner_email(self) -> str | None:
        return None

    @owner_email.setter
    def owner_email(self, value: str | None) -> None:
        pass

    @property
    def tenant_fullname(self) -> str | None:
        return None

    @tenant_fullname.setter
    def tenant_fullname(self, value: str | None) -> None:
        pass

    @property
    def tenant_email(self) -> str | None:
        return None

    @tenant_email.setter
    def tenant_email(self, value: str | None) -> None:
        pass

    @property
    def initial_amount_to_pay_status(self) -> str | None:
        return None

    @initial_amount_to_pay_status.setter
    def initial_amount_to_pay_status(self, value: str | None) -> None:
        pass

    @property
    def contract(self) -> bool:
        return False

    @contract.setter
    def contract(self, value: bool) -> None:
        pass

    @property
    def nameplan(self) -> str | None:
        return None

    @nameplan.setter
    def nameplan(self, value: str | None) -> None:
        pass

    @property
    def description(self) -> str | None:
        return None

    @description.setter
    def description(self, value: str | None) -> None:
        pass

    @property
    def trialdays(self) -> str | None:
        return None

    @trialdays.setter
    def trialdays(self, value: str | None) -> None:
        pass

    @property
    def features(self) -> str | None:
        return None

    @features.setter
    def features(self, value: str | None) -> None:
        pass

    @property
    def timedays(self) -> str | None:
        return None

    @timedays.setter
    def timedays(self, value: str | None) -> None:
        pass

    @property
    def cost(self) -> str | None:
        return None

    @cost.setter
    def cost(self, value: str | None) -> None:
        pass

    @property
    def code(self) -> str | None:
        return None

    @code.setter
    def code(self, value: str | None) -> None:
        pass

    @property
    def status(self) -> str | None:
        return None

    @status.setter
    def status(self, value: str | None) -> None:
        pass

    @property
    def created_at(self) -> datetime:
        return self.booked_at

    @created_at.setter
    def created_at(self, value: datetime) -> None:
        pass

    @property
    def updated_at(self) -> datetime:
        return self.booked_at

    @updated_at.setter
    def updated_at(self, value: datetime) -> None:
        pass


class HouseRental(Base):
    __tablename__ = "house_rentals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    address: Mapped[str] = mapped_column(String(255), nullable=False)
    nightly_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    bedrooms: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    bathrooms: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        "updatedAt",
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )