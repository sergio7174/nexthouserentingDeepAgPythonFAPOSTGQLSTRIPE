# backend-pg-python/app/routers/houses.py
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import os
from pathlib import Path
import random
import time
from typing import Any

from fastapi import APIRouter, Depends, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import and_, desc, select
from sqlalchemy.orm import Session

from app.db.db import get_db
from app.models.models import House

router = APIRouter(prefix="/api/house", tags=["houses"])

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


class DeleteHouseImagePayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    image: str | None = None
    imagePath: str | None = None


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


def _serialize_house(house: House | None) -> dict[str, Any] | None:
    if house is None:
        return None
    return {
        "_id": str(house.id),
        "id": str(house.id),
        "houseCode": house.house_code,
        "ownerId": str(house.owner_id) if house.owner_id is not None else None,
        "ownerfullname": house.owner_fullname,
        "owneremail": house.owner_email,
        "description": house.description,
        "booked": house.booked,
        "pincode": house.pincode,
        "state": house.state,
        "city": house.city,
        "street": house.street,
        "landmark": house.landmark,
        "totalRooms": house.total_rooms,
        "legalDocuments": house.legal_documents,
        "RentPrice": float(house.rent_price) if house.rent_price is not None else None,
        "image": house.image,
        "createdAt": house.created_at.isoformat() if house.created_at else None,
        "updatedAt": house.updated_at.isoformat() if house.updated_at else None,
    }


async def _save_house_upload(upload: UploadFile) -> str:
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


def _to_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes"}
    return bool(value)


# 1. POST /api/house/createhouse -> PostcreateHouse
@router.post("/createhouse")
async def post_create_house(request: Request, db: Session = Depends(get_db)):
    body, file = await _extract_body_and_file(request)

    if file is not None and file.filename:
        image_path = await _save_house_upload(file)
    else:
        image_path = "/uploads/default-house.jpg"

    house_code = _optional_str(body.get("houseCode"))

    try:
        if house_code:
            existing_stmt = select(House).where(House.house_code == house_code)
            if db.scalars(existing_stmt).first() is not None:
                return JSONResponse(
                    status_code=401,
                    content={"message": "houseCode already exits"},
                )

        now = datetime.now(timezone.utc)
        new_house = House(
            house_code=house_code,
            owner_id=_optional_str(body.get("ownerId")),
            owner_fullname=_optional_str(body.get("ownerfullname")),
            owner_email=_optional_str(body.get("owneremail")),
            description=_optional_str(body.get("description")),
            booked=_to_bool(body.get("booked"), default=False),
            pincode=_optional_str(body.get("pincode")),
            state=_optional_str(body.get("state")),
            city=_optional_str(body.get("city")),
            street=_optional_str(body.get("street")),
            landmark=_optional_str(body.get("landmark")),
            total_rooms=_optional_str(body.get("totalRooms")),
            legal_documents=_optional_str(body.get("legalDocuments")),
            rent_price=_parse_decimal(body.get("RentPrice")),
            image=image_path,
            created_at=now,
            updated_at=now,
        )

        db.add(new_house)
        db.commit()
        db.refresh(new_house)

        return JSONResponse(
            status_code=200,
            content={
                "NewHouse": _serialize_house(new_house),
                "message": "House Created Successfully ..",
            },
        )
    except Exception as exc:
        db.rollback()
        return JSONResponse(
            status_code=500,
            content={"message": f"Error creating House: {exc}", "error": str(exc)},
        )


# 2. POST /api/house/delete-image -> PostdeleteImageCtrl
@router.post("/delete-image")
async def post_delete_image(payload: DeleteHouseImagePayload):
    target_path = payload.image or payload.imagePath
    if not target_path:
        return JSONResponse(status_code=200, content={"message": "File not found"})

    candidate = Path(target_path)
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate

    try:
        if not candidate.exists():
            return JSONResponse(status_code=200, content={"message": "File not found"})
        candidate.unlink()
        return JSONResponse(
            status_code=200, content={"message": "File deleted successfully"}
        )
    except Exception as exc:
        return JSONResponse(
            status_code=200,
            content={"message": "Error deleting file", "error": str(exc)},
        )


# 3. GET /api/house/listAllHouses -> GetListAllHouses
@router.get("/listAllHouses")
async def get_list_all_houses(db: Session = Depends(get_db)):
    try:
        stmt = select(House).order_by(desc(House.created_at)).limit(12)
        rows = db.scalars(stmt).all()
        houses = [_serialize_house(row) for row in rows]

        if len(houses) > 0:
            return JSONResponse(
                status_code=200,
                content={"success": True, "data": houses},
            )

        return JSONResponse(
            status_code=401,
            content={"success": False},
        )
    except Exception as exc:
        return JSONResponse(
            status_code=401,
            content={
                "message": f"get all Houses api issue : {exc}",
                "error": str(exc),
            },
        )


# 4. GET /api/house/GetListAllHousesByOwnerId/:ownerId -> GetListAllHousesByOwnerId
@router.get("/GetListAllHousesByOwnerId/{owner_id}")
async def get_list_all_houses_by_owner_id(
    owner_id: str, db: Session = Depends(get_db)
):
    try:
        stmt = (
            select(House)
            .where(House.owner_id == owner_id.strip())
            .order_by(desc(House.created_at))
            .limit(12)
        )
        rows = db.scalars(stmt).all()
        houses = [_serialize_house(row) for row in rows]
        return JSONResponse(
            status_code=200,
            content={
                "message": "All Houses fetched successfully for owner Id",
                "total": len(houses),
                "houses": houses,
            },
        )
    except Exception as exc:
        return JSONResponse(
            status_code=401,
            content={
                "message": f"get all Houses api issue : {exc}",
                "error": str(exc),
            },
        )


# 5. GET /api/house/listAllHousesBookedFalse -> GetListAllHousesBookedFalse
@router.get("/listAllHousesBookedFalse")
async def get_list_all_houses_booked_false(db: Session = Depends(get_db)):
    try:
        stmt = (
            select(House)
            .order_by(desc(House.created_at))
            .limit(12)
        )
        rows = db.scalars(stmt).all()
        houses = [_serialize_house(row) for row in rows]
        return JSONResponse(
            status_code=200,
            content={
                "message": "All Bookings fetched successfully",
                "total": len(houses),
                "houses": houses,
            },
        )
    except Exception as exc:
        return JSONResponse(
            status_code=200,
            content={
                "message": f"get all Bookings api issue : {exc}",
                "error": str(exc),
            },
        )


# 6. GET /api/house/listAllbyOwnerBfalse/:ownerId -> GetListAllHousesByOwnerBfalse
@router.get("/listAllbyOwnerBfalse/{owner_id}")
async def get_list_all_houses_by_owner_b_false(
    owner_id: str, db: Session = Depends(get_db)
):
    if not owner_id:
        return JSONResponse(
            status_code=400,
            content={"message": "ownerId is required to fetch houses by owner"},
        )

    try:
        stmt = (
            select(House)
            .where(House.owner_id == owner_id.strip())
            .order_by(desc(House.created_at))
            .limit(12)
        )
        rows = db.scalars(stmt).all()
        houses = [_serialize_house(row) for row in rows]
        return JSONResponse(
            status_code=200,
            content={
                "message": "All Houses fetched successfully for owner and booked: false",
                "total": len(houses),
                "availableHousesRaw": houses,
            },
        )
    except Exception as exc:
        return JSONResponse(
            status_code=401,
            content={
                "message": f"get all Houses api issue : {exc}",
                "error": str(exc),
            },
        )


# 7. GET /api/house/listAllbyOwnerBtrue/:ownerId -> GetListAllHousesByOwnerBtrue
@router.get("/listAllbyOwnerBtrue/{owner_id}")
async def get_list_all_houses_by_owner_b_true(
    owner_id: str, db: Session = Depends(get_db)
):
    print("Im at routes.houses - line 313 - /listAllbyOwnerBtrue ")
    if not owner_id:
        return JSONResponse(
            status_code=400,
            content={"message": "ownerId is required to fetch houses by owner"},
        )

    try:
        stmt = (
            select(House)
            .where(House.owner_id == owner_id.strip())
            .order_by(desc(House.created_at))
            .limit(12)
        )
        rows = db.scalars(stmt).all()
        houses = [_serialize_house(row) for row in rows]
        return JSONResponse(
            status_code=200,
            content={
                "message": "Houses fetched successfully for owner and booked: true",
                "total": len(houses),
                "houses": houses,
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


# 8. GET /api/house/get-single-House/:id -> GetSingleHouseCtrl
@router.get("/get-single-House/{house_id}")
async def get_single_house(house_id: str, db: Session = Depends(get_db)):
    parsed_id = _parse_positive_int(house_id)
    if parsed_id is None:
        return JSONResponse(status_code=400, content={"message": "Invalid house id"})

    try:
        house = db.get(House, parsed_id)
        if not house:
            return JSONResponse(
                status_code=404,
                content={"message": "House not found"},
            )
        return JSONResponse(
            status_code=200,
            content={
                "message": "Single House Fetched Successfully",
                "house": _serialize_house(house),
            },
        )
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={
                "message": f"get single House api issue : {exc}",
                "error": str(exc),
            },
        )


# 9. DELETE /api/house/delete-house/:id -> deleteHouseCtrl
@router.delete("/delete-house/{house_id}")
async def delete_house(house_id: str, db: Session = Depends(get_db)):
    parsed_id = _parse_positive_int(house_id)
    if parsed_id is None:
        return JSONResponse(status_code=400, content={"message": "Invalid house id"})

    try:
        house = db.get(House, parsed_id)
        if house is not None:
            db.delete(house)
            db.commit()
        return JSONResponse(
            status_code=200,
            content={"message": "House Deleted Successfully"},
        )
    except Exception as exc:
        db.rollback()
        return JSONResponse(
            status_code=401,
            content={
                "message": f"delete House api issue : {exc}",
                "error": str(exc),
            },
        )


# 10. PUT /api/house/update-house/:id -> PutupdateHouseCtrl
@router.put("/update-house/{house_id}")
async def put_update_house(
    house_id: str, request: Request, db: Session = Depends(get_db)
):
    parsed_id = _parse_positive_int(house_id)
    if parsed_id is None:
        return JSONResponse(status_code=400, content={"message": "Invalid house id"})

    body, file = await _extract_body_and_file(request)

    saved_path: str | None = None
    if file is not None and file.filename:
        saved_path = await _save_house_upload(file)

    try:
        house = db.get(House, parsed_id)
        if house is None:
            return JSONResponse(
                status_code=401,
                content={"message": "House Not updated successfully"},
            )

        house.house_code = _optional_str(body.get("houseCode"))
        house.owner_id = _optional_str(body.get("ownerId"))
        house.description = _optional_str(body.get("description"))
        house.booked = _to_bool(body.get("booked"), default=False)
        house.pincode = _optional_str(body.get("pincode"))
        house.state = _optional_str(body.get("state"))
        house.city = _optional_str(body.get("city"))
        house.street = _optional_str(body.get("street"))
        house.landmark = _optional_str(body.get("landmark"))
        house.total_rooms = _optional_str(body.get("totalRooms"))
        house.legal_documents = _optional_str(body.get("legalDocuments"))
        house.rent_price = _parse_decimal(body.get("RentPrice"))
        house.image = saved_path
        house.updated_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(house)

        return JSONResponse(
            status_code=200,
            content={
                "message": "House updated successfully",
                "updatedHouse": _serialize_house(house),
            },
        )
    except Exception as exc:
        db.rollback()
        return JSONResponse(
            status_code=500,
            content={"message": f"Error updating House: {exc}"},
        )


# 11. PUT /api/house/update-housebooked/:id -> PutupdateHouseBookedCtrl
@router.put("/update-housebooked/{house_id}")
async def put_update_house_booked(
    house_id: str, request: Request, db: Session = Depends(get_db)
):
    parsed_id = _parse_positive_int(house_id)
    if parsed_id is None:
        return JSONResponse(status_code=400, content={"message": "Invalid house id"})

    body, _file = await _extract_body_and_file(request)

    try:
        house = db.get(House, parsed_id)
        if house is None:
            return JSONResponse(
                status_code=401,
                content={"message": "House Not updated successfully"},
            )

        house.booked = _to_bool(body.get("booked"), default=False)
        house.updated_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(house)

        return JSONResponse(
            status_code=200,
            content={
                "message": "House updated successfully",
                "updatedHousebooked": _serialize_house(house),
            },
        )
    except Exception as exc:
        db.rollback()
        return JSONResponse(
            status_code=500,
            content={"message": f"Error updating House: {exc}"},
        )


# 12. PUT /api/house/update-houseOLdImage/:id -> PutupdateHouseOldImageCtrl
@router.put("/update-houseOLdImage/{house_id}")
async def put_update_house_old_image(
    house_id: str, request: Request, db: Session = Depends(get_db)
):
    if not house_id:
        return JSONResponse(
            status_code=400,
            content={"message": "House id is required"},
        )

    parsed_id = _parse_positive_int(house_id)
    if parsed_id is None:
        return JSONResponse(status_code=400, content={"message": "Invalid house id"})

    body, _file = await _extract_body_and_file(request)

    try:
        house = db.get(House, parsed_id)
        if house is None:
            return JSONResponse(
                status_code=404,
                content={"message": "House not found"},
            )

        house.house_code = _optional_str(body.get("houseCode"))
        house.owner_id = _optional_str(body.get("ownerId"))
        house.description = _optional_str(body.get("description"))
        house.booked = _to_bool(body.get("booked"), default=False)
        house.pincode = _optional_str(body.get("pincode"))
        house.state = _optional_str(body.get("state"))
        house.city = _optional_str(body.get("city"))
        house.street = _optional_str(body.get("street"))
        house.landmark = _optional_str(body.get("landmark"))
        house.total_rooms = _optional_str(body.get("totalRooms"))
        house.legal_documents = _optional_str(body.get("legalDocuments"))
        house.rent_price = _parse_decimal(body.get("RentPrice"))
        house.image = _optional_str(body.get("image"))
        house.updated_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(house)

        return JSONResponse(
            status_code=200,
            content={
                "message": "House updated successfully",
                "updatedHouse": _serialize_house(house),
            },
        )
    except Exception as exc:
        db.rollback()
        return JSONResponse(
            status_code=500,
            content={"message": f"update House api issue: {exc}", "error": str(exc)},
        )