# backend-pg-python/app/main.py
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import models  # noqa: F401
from app.db.db import Base, engine, get_db

from app.routers.agent import router as agent_router
from app.routers.auth import router as auth_router
from app.routers.bookings import router as bookings_router
from app.routers.houses import router as houses_router
from app.routers.metrics import router as metrics_router
from app.routers.payments import router as payments_router
from app.routers.users import router as users_router

uploads_dir = Path("uploads")
uploads_dir.mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        Base.metadata.create_all(bind=engine)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        print(f"[PostgreSQL] Connected successfully to database: '{engine.url.database}'")
    except Exception as exc:
        print(f"[PostgreSQL] Startup connection failed: {exc}")
    yield
    engine.dispose()
    print("[PostgreSQL] Connection pool closed")


app = FastAPI(title="House Renting Backend (FastAPI + PostgreSQL)", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/uploads", StaticFiles(directory=str(uploads_dir)), name="uploads")
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(bookings_router)
app.include_router(houses_router)
app.include_router(metrics_router)
app.include_router(payments_router)
app.include_router(agent_router)


@app.get("/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        db_name = engine.url.database
        print(f"[PostgreSQL] Health check OK -> connected to '{db_name}'")
        return {
            "status": "ok",
            "database": "postgresql",
            "connected": True,
            "dbName": db_name,
        }
    except Exception as exc:
        print(f"[PostgreSQL] Health check FAILED -> {exc}")
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "database": "postgresql",
                "connected": False,
                "error": str(exc),
            },
        )


# Start your FastAPI server:
# PowerShell (inside backend-pg-python)
# .\venv\Scripts\Activate.ps1
# uvicorn app.main:app --reload --host 0.0.0.0 --port 8000