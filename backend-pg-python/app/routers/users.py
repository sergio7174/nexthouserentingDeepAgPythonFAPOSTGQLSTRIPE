# backend-pg-python/app/routers/users.py
from datetime import datetime, timezone
import os
from pathlib import Path
import random
import time
from typing import Any
from uuid import UUID

import bcrypt
from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.db.db import get_db
from app.models.models import User

router = APIRouter(prefix="/api/user", tags=["users"])

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


class DeleteImagePayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    image: str | None = None
    imagePath: str | None = None


class UpdateUserPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    fullName: str | None = None
    email: str | None = None
    uemail: str | None = None
    password: str | None = None
    ide: str | None = None
    phoneNumber: str | None = None
    role: str | None = None
    image: str | None = None


class UpdatePasswordPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    password: str | None = None
    newPassword: str | None = None


def _parse_user_id(value: str) -> UUID | None:
    try:
        return UUID(str(value).strip())
    except (ValueError, AttributeError, TypeError):
        return None


def _serialize_user(user: User | None) -> dict[str, Any] | None:
    if user is None:
        return None
    return {
        "_id": str(user.id),
        "id": str(user.id),
        "fullName": user.full_name,
        "email": user.email,
        "uemail": user.uemail,
        "ide": user.ide,
        "phoneNumber": user.phone_number,
        "role": user.role,
        "image": user.image,
        "createdAt": user.created_at.isoformat() if user.created_at else None,
        "updatedAt": user.updated_at.isoformat() if user.updated_at else None,
    }


async def _save_user_upload(upload: UploadFile) -> str:
    ext = Path(upload.filename or "").suffix or ".jpg"
    unique_suffix = f"{int(time.time() * 1000)}-{random.randint(0, 999_999_999)}"
    filename = f"user-{unique_suffix}{ext}"
    disk_path = UPLOAD_DIR / filename
    content = await upload.read()
    disk_path.write_bytes(content)
    return os.path.join("uploads", filename)


def _hash_password_bcrypt(raw_password: str) -> str:
    hashed = bcrypt.hashpw(raw_password.encode("utf-8"), bcrypt.gensalt(rounds=10))
    return hashed.decode("utf-8")


@router.post("/delete-image")
async def delete_image(payload: DeleteImagePayload):
    target_path = payload.image or payload.imagePath
    if not target_path:
        return JSONResponse(status_code=200, content={"message": "File not found"})

    candidate = Path(target_path)
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate

    try:
        if not candidate.exists():
            return JSONResponse(
                status_code=200, content={"message": "File not found"}
            )
        candidate.unlink()
        return JSONResponse(
            status_code=200, content={"message": "File deleted successfully"}
        )
    except Exception as exc:
        return JSONResponse(
            status_code=200,
            content={"message": "Error deleting file", "error": str(exc)},
        )


@router.get("/getallusers")
async def get_all_users(db: Session = Depends(get_db)):
    try:
        stmt = select(User).order_by(desc(User.created_at)).limit(12)
        rows = db.scalars(stmt).all()
        all_users = [_serialize_user(row) for row in rows]
        return JSONResponse(
            status_code=200,
            content={"success": True, "data": all_users},
        )
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "message": "Error fetching users data",
                "error": str(exc),
            },
        )


@router.get("/uemailcheck/{uemail}")
async def check_user_email(uemail: str, db: Session = Depends(get_db)):
    if not isinstance(uemail, str) or not uemail.strip():
        return JSONResponse(status_code=400, content={"message": "Invalid email"})

    try:
        stmt = select(User).where(User.uemail == uemail).limit(50)
        rows = db.scalars(stmt).all()
        docs = [_serialize_user(row) for row in rows]
        return JSONResponse(status_code=200, content=docs)
    except Exception:
        return JSONResponse(
            status_code=403, content="Error in Finding the Doc"
        )


@router.get("/getuserbyid/{userid}")
async def get_user_by_id(userid: str, db: Session = Depends(get_db)):
    parsed_id = _parse_user_id(userid)
    if parsed_id is None:
        return JSONResponse(status_code=400, content={"message": "Invalid user id"})

    try:
        user = db.get(User, parsed_id)
        return JSONResponse(status_code=200, content=_serialize_user(user))
    except Exception:
        return JSONResponse(
            status_code=403, content="Error in Finding the Doc"
        )


@router.put("/updateuser/{userid}")
async def update_user_keep_image(
    userid: str, payload: UpdateUserPayload, db: Session = Depends(get_db)
):
    parsed_id = _parse_user_id(userid)
    if parsed_id is None:
        return JSONResponse(
            status_code=400, content="No record with given Id "
        )

    try:
        user = db.get(User, parsed_id)
        if user is None:
            return JSONResponse(
                status_code=401,
                content={"message": "User Not updated successfully"},
            )

        user.full_name = payload.fullName
        user.email = payload.email
        if payload.uemail is not None:
            user.uemail = payload.uemail
        user.password = payload.password
        user.ide = payload.ide
        user.phone_number = payload.phoneNumber
        user.role = payload.role
        user.image = payload.image
        user.updated_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(user)
        return JSONResponse(
            status_code=200,
            content={
                "message": "User updated successfully",
                "data": _serialize_user(user),
            },
        )
    except Exception as exc:
        db.rollback()
        return JSONResponse(
            status_code=500,
            content={"message": "Error in Update User", "error": str(exc)},
        )


@router.put("/updateuserNewImage/{userid}")
async def update_user_new_image(
    userid: str,
    request: Request,
    db: Session = Depends(get_db),
    image: UploadFile | None = File(default=None),
    fullName: str | None = Form(default=None),
    email: str | None = Form(default=None),
    password: str | None = Form(default=None),
    ide: str | None = Form(default=None),
    role: str | None = Form(default=None),
    phoneNumber: str | None = Form(default=None),
):
    parsed_id = _parse_user_id(userid)
    if parsed_id is None:
        return JSONResponse(
            status_code=400, content="No record with given Id "
        )

    try:
        user = db.get(User, parsed_id)
        if user is None:
            return JSONResponse(
                status_code=401,
                content={"message": "User Not updated successfully"},
            )

        form_values: dict[str, Any] = {}
        if request.headers.get("content-type", "").startswith("multipart/form-data"):
            form = await request.form()
            for k, v in form.items():
                if k != "image" and not hasattr(v, "filename"):
                    form_values[k] = v

        saved_image_path: str | None = None
        if image is not None and image.filename:
            saved_image_path = await _save_user_upload(image)

        user.full_name = (
            fullName if fullName is not None else form_values.get("fullName")
        )
        user.email = email if email is not None else form_values.get("email")
        user.password = password if password is not None else form_values.get("password")
        user.ide = ide if ide is not None else form_values.get("ide")
        user.role = role if role is not None else form_values.get("role")
        user.phone_number = (
            phoneNumber if phoneNumber is not None else form_values.get("phoneNumber")
        )
        user.image = saved_image_path
        user.updated_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(user)
        return JSONResponse(
            status_code=200,
            content={
                "message": "User updated successfully",
                "data": _serialize_user(user),
            },
        )
    except Exception as exc:
        db.rollback()
        return JSONResponse(
            status_code=500,
            content={"message": "Error in Update User", "error": str(exc)},
        )


@router.get("/profile/{userid}")
async def get_profile_data(userid: str, db: Session = Depends(get_db)):
    parsed_id = _parse_user_id(userid)
    if parsed_id is None:
        return JSONResponse(status_code=400, content={"message": "Invalid user id"})

    try:
        user = db.get(User, parsed_id)
        return JSONResponse(status_code=200, content=_serialize_user(user))
    except Exception:
        return JSONResponse(
            status_code=403, content="Error in Finding the Doc"
        )


@router.put("/updatepassword/{user_id}")
async def update_password(
    user_id: str, payload: UpdatePasswordPayload, db: Session = Depends(get_db)
):
    parsed_id = _parse_user_id(user_id)
    if parsed_id is None:
        return JSONResponse(status_code=400, content={"message": "Invalid user id"})

    raw_password = payload.password or payload.newPassword
    if not raw_password:
        return JSONResponse(
            status_code=400, content={"message": "Password is required"}
        )

    hashed_password = _hash_password_bcrypt(raw_password)

    try:
        user = db.get(User, parsed_id)
        if user is None:
            return JSONResponse(
                status_code=401,
                content={"message": "Password Not updated successfully"},
            )

        user.password = hashed_password
        user.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(user)
        return JSONResponse(
            status_code=200,
            content={
                "message": "Password updated successfully",
                "updatedUserPassword": _serialize_user(user),
            },
        )
    except Exception as exc:
        db.rollback()
        return JSONResponse(
            status_code=500,
            content={"message": "Error updating password", "error": str(exc)},
        )


@router.delete("/delete-user/{user_id}")
async def delete_user(user_id: str, db: Session = Depends(get_db)):
    parsed_id = _parse_user_id(user_id)
    if parsed_id is None:
        return JSONResponse(status_code=400, content={"message": "Invalid user id"})

    try:
        user = db.get(User, parsed_id)
        if user is not None:
            db.delete(user)
            db.commit()
        return JSONResponse(
            status_code=200, content={"message": "User Deleted Successfully"}
        )
    except Exception as exc:
        db.rollback()
        return JSONResponse(
            status_code=401,
            content={"message": f"delete user api issue : {exc}", "error": str(exc)},
        )