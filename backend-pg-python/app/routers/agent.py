# backend-pg-python/app/routers/agent.py
from datetime import datetime, timezone
from decimal import Decimal
import json
import os
import time
from typing import Annotated, Any, TypedDict

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.types import Command, interrupt
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.db import get_db
from app.models.models import Booking, House, User

load_dotenv()

router = APIRouter(prefix="/api/agent", tags=["agent"])

MAX_MESSAGE_LENGTH = 2000
MAX_THREAD_ID_LENGTH = 120
RATE_LIMIT_WINDOW_SECONDS = 60
RATE_LIMIT_MAX_REQUESTS = 20

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct")
DEFAULT_TENANT_ID = os.getenv("DEFAULT_TENANT_ID", "").strip()

print(f"[AgentRouter] OpenRouter API key configured: {bool(OPENROUTER_API_KEY)}")

_rate_limit_buckets: dict[str, list[float]] = {}


class AgentTurnPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    thread_id: str | None = None
    message: str | None = None
    decision: str | dict[str, Any] | None = None
    tenant_id: str | None = None


class ListHousesInput(BaseModel):
    limit: int = Field(default=5, ge=1, le=25)


class CreateBookingInput(BaseModel):
    house_id: str = Field(description="House ID or houseCode such as ARTPTO05")
    tenant_id: str = Field(
        default="unknown",
        description="Tenant User ID if provided, otherwise 'unknown'",
    )
    check_in_date: str = Field(description="Check-in date in YYYY-MM-DD format")
    check_out_date: str = Field(description="Check-out date in YYYY-MM-DD format")


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]


def _parse_positive_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        parsed = int(str(value).strip())
        return parsed if parsed > 0 else None
    except (ValueError, TypeError):
        return None


def _get_session_from_config(config: RunnableConfig | None) -> Session | None:
    if not config:
        return None
    configurable = config.get("configurable") or {}
    db = configurable.get("db")
    return db if isinstance(db, Session) else None


def _check_rate_limit(client_key: str) -> bool:
    now = time.time()
    window_start = now - RATE_LIMIT_WINDOW_SECONDS
    timestamps = [ts for ts in _rate_limit_buckets.get(client_key, []) if ts > window_start]
    if len(timestamps) >= RATE_LIMIT_MAX_REQUESTS:
        _rate_limit_buckets[client_key] = timestamps
        return False
    timestamps.append(now)
    _rate_limit_buckets[client_key] = timestamps
    return True


def _validate_turn_body(raw_body: dict[str, Any]) -> tuple[bool, int, str]:
    thread_id = raw_body.get("thread_id")
    message = raw_body.get("message")
    decision = raw_body.get("decision")
    tenant_id = raw_body.get("tenant_id")

    if not isinstance(thread_id, str) or len(thread_id.strip()) == 0:
        return False, 400, "thread_id is required"

    if len(thread_id.strip()) > MAX_THREAD_ID_LENGTH:
        return False, 400, f"thread_id exceeds {MAX_THREAD_ID_LENGTH} character limit"

    if message is not None and not isinstance(message, str):
        return False, 400, "message must be a string"

    if isinstance(message, str) and len(message) > MAX_MESSAGE_LENGTH:
        return False, 400, f"message exceeds {MAX_MESSAGE_LENGTH} character limit"

    if decision is None and (not isinstance(message, str) or len(message.strip()) == 0):
        return False, 400, "message is required when decision is not provided"

    if tenant_id is not None and not isinstance(tenant_id, str):
        return False, 400, "tenant_id must be a string"

    if decision is not None:
        is_valid_str = isinstance(decision, str) and decision in {"approve", "reject"}
        is_valid_obj = (
            isinstance(decision, dict)
            and isinstance(decision.get("approved"), bool)
        )
        if not (is_valid_str or is_valid_obj):
            return (
                False,
                400,
                'Invalid decision payload. Expected "approve", "reject", or { approved: boolean }.',
            )

    return True, 200, ""


def _find_house_by_id_or_code(db: Session, house_identifier: str) -> House | None:
    cleaned = house_identifier.strip()
    if not cleaned:
        return None
    parsed_id = _parse_positive_int(cleaned)
    if parsed_id is not None:
        by_id = db.get(House, parsed_id)
        if by_id is not None:
            return by_id
    stmt = select(House).where(House.house_code == cleaned)
    return db.scalars(stmt).first()


def _resolve_tenant_info(db: Session, raw_tenant_id: str | None = None) -> dict[str, Any]:
    parsed_raw = _parse_positive_int(raw_tenant_id)
    if parsed_raw is not None:
        user_by_id = db.get(User, parsed_raw)
        if user_by_id is not None:
            return {
                "tenantId": str(user_by_id.id),
                "tenantfullname": user_by_id.full_name,
                "tenantemail": user_by_id.email,
            }
        return {
            "tenantId": str(parsed_raw),
            "tenantfullname": None,
            "tenantemail": None,
        }

    parsed_default = _parse_positive_int(DEFAULT_TENANT_ID)
    if parsed_default is not None:
        default_user = db.get(User, parsed_default)
        return {
            "tenantId": str(default_user.id) if default_user else str(parsed_default),
            "tenantfullname": default_user.full_name if default_user else None,
            "tenantemail": default_user.email if default_user else None,
        }

    fallback_user = db.scalars(select(User).limit(1)).first()
    if fallback_user is not None:
        return {
            "tenantId": str(fallback_user.id),
            "tenantfullname": fallback_user.full_name,
            "tenantemail": fallback_user.email,
        }

    return {
        "tenantId": None,
        "tenantfullname": None,
        "tenantemail": None,
    }


def _parse_iso_date(date_str: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except Exception:
        return None


@tool("list_houses", args_schema=ListHousesInput)
async def list_houses_tool(
    limit: int = 5, config: RunnableConfig | None = None
) -> str:
    """List available rental houses from PostgreSQL."""
    db = _get_session_from_config(config)
    if db is None:
        return json.dumps([])

    stmt = select(House).limit(limit)
    rows = db.scalars(stmt).all()
    serialized = [
        {
            "_id": str(house.id),
            "id": house.id,
            "houseCode": house.house_code,
            "city": house.city,
            "state": house.state,
            "RentPrice": float(house.rent_price) if house.rent_price is not None else None,
        }
        for house in rows
    ]
    return json.dumps(serialized)


@tool("create_booking", args_schema=CreateBookingInput)
async def create_booking_tool(
    house_id: str,
    check_in_date: str,
    check_out_date: str,
    tenant_id: str = "unknown",
    config: RunnableConfig | None = None,
) -> str:
    """Create a house booking in PostgreSQL after human approval using a house ID or houseCode."""
    configurable = (config or {}).get("configurable", {})
    effective_tenant_id = configurable.get("tenant_id") or tenant_id

    decision = interrupt(
        {
            "action": "create_booking",
            "args": {
                "house_id": house_id,
                "tenant_id": effective_tenant_id,
                "check_in_date": check_in_date,
                "check_out_date": check_out_date,
            },
        }
    )

    approved = decision == "approve" or (
        isinstance(decision, dict) and decision.get("approved") is True
    )
    if not approved:
        return json.dumps(
            {
                "status": "rejected",
                "message": "Booking creation was rejected by the user; no database record was created.",
            }
        )

    db = _get_session_from_config(config)
    if db is None:
        return json.dumps(
            {
                "status": "error",
                "message": "Database session is unavailable in agent context.",
            }
        )

    try:
        house = _find_house_by_id_or_code(db, house_id)
        if house is None:
            return json.dumps(
                {
                    "status": "error",
                    "message": f'House not found for identifier "{house_id}".',
                }
            )

        check_in = _parse_iso_date(check_in_date)
        check_out = _parse_iso_date(check_out_date)

        if check_in is not None and check_out is not None:
            rental_days = max(0, round((check_out - check_in).total_seconds() / 86400))
        else:
            rental_days = 0

        nightly_rate_float = float(house.rent_price) if house.rent_price is not None else 0.0
        total_amount_float = nightly_rate_float * max(1, rental_days)
        tenant_info = _resolve_tenant_info(db, effective_tenant_id)
        now = datetime.now(timezone.utc)

        resolved_tenant_id = (
            str(tenant_info["tenantId"]) if tenant_info.get("tenantId") is not None else None
        )

        new_booking = Booking(
            owner_id=house.owner_id,
            owner_fullname=house.owner_fullname,
            owner_email=house.owner_email,
            tenant_id=resolved_tenant_id,
            tenant_fullname=tenant_info.get("tenantfullname"),
            tenant_email=tenant_info.get("tenantemail"),
            house_id=str(house.id),
            house_code=house.house_code,
            state=house.state,
            city=house.city,
            street=house.street,
            image=house.image,
            booked_at=now,
            contract_init_day=check_in if check_in is not None else now,
            left_days=rental_days,
            rent_price=Decimal(str(nightly_rate_float)),
            initial_amount_to_pay=Decimal(str(round(total_amount_float, 2))),
            initial_amount_to_pay_status="unpaid",
            notification=f"Stay {check_in_date} to {check_out_date}"[:100],
            created_at=now,
            updated_at=now,
        )

        db.add(new_booking)
        db.commit()
        db.refresh(new_booking)

        return json.dumps(
            {
                "status": "created",
                "bookingId": str(new_booking.id),
                "tenantId": resolved_tenant_id,
                "houseCode": new_booking.house_code,
                "paymentStatus": new_booking.initial_amount_to_pay_status,
            }
        )
    except Exception as exc:
        db.rollback()
        return json.dumps(
            {
                "status": "error",
                "message": f"Failed to create booking in PostgreSQL: {exc}",
            }
        )


tools = [list_houses_tool, create_booking_tool]
tool_node = ToolNode(tools)


def _build_llm():
    if not OPENROUTER_API_KEY:
        raise RuntimeError(
            "OPENROUTER_API_KEY is required to initialize the rental agent."
        )
    return ChatOpenAI(
        model=OPENROUTER_MODEL,
        temperature=0,
        max_completion_tokens=512,
        api_key=SecretStr(OPENROUTER_API_KEY),
        base_url="https://openrouter.ai/api/v1",
    ).bind_tools(tools)


async def call_model(state: AgentState) -> dict[str, Any]:
    llm = _build_llm()
    system_prompt = SystemMessage(
        content="You are a concise rental assistant. Use list_houses for lookups and create_booking when asked to book a house."
    )
    response = await llm.ainvoke([system_prompt, *state["messages"]])
    return {"messages": [response]}


checkpointer = MemorySaver()
graph_builder = StateGraph(AgentState)
graph_builder.add_node("agent", call_model)
graph_builder.add_node("tools", tool_node)
graph_builder.add_edge(START, "agent")
graph_builder.add_conditional_edges(
    "agent",
    tools_condition,
    {
        "tools": "tools",
        END: END,
    },
)
graph_builder.add_edge("tools", "agent")
graph = graph_builder.compile(checkpointer=checkpointer)


def _extract_auth_tenant_id(request: Request) -> str | None:
    auth_obj = getattr(request.state, "auth", None)
    if isinstance(auth_obj, dict):
        tenant = auth_obj.get("tenantId")
        if isinstance(tenant, str) and tenant.strip():
            return tenant.strip()
    header_tenant = request.headers.get("x-tenant-id")
    if header_tenant and header_tenant.strip():
        return header_tenant.strip()
    return None


@router.post("/turn")
async def agent_turn(
    request: Request, payload: AgentTurnPayload, db: Session = Depends(get_db)
):
    client_ip = request.client.host if request.client else "unknown"
    if not _check_rate_limit(client_ip):
        return JSONResponse(
            status_code=429,
            content={
                "message": "Too many agent requests. Please wait a minute and try again."
            },
        )

    raw_body = payload.model_dump()
    is_valid, status_code, error_msg = _validate_turn_body(raw_body)
    if not is_valid:
        return JSONResponse(status_code=status_code, content={"message": error_msg})

    scoped_thread_id_for_error: str | None = None

    try:
        assert payload.thread_id is not None
        decision = payload.decision

        verified_tenant_id = _extract_auth_tenant_id(request)
        if not verified_tenant_id:
            resolved = _resolve_tenant_info(db, payload.tenant_id)
            if resolved.get("tenantId") is not None:
                verified_tenant_id = str(resolved["tenantId"])

        if not verified_tenant_id:
            print("[AgentRouter] Rejected agent turn due to missing tenant context")
            return JSONResponse(
                status_code=401,
                content={"message": "Authenticated tenant context required"},
            )

        raw_thread_id = payload.thread_id.strip()
        scoped_thread_id = (
            raw_thread_id
            if raw_thread_id.startswith(f"{verified_tenant_id}::")
            else f"{verified_tenant_id}::{raw_thread_id}"
        )
        scoped_thread_id_for_error = scoped_thread_id

        config: RunnableConfig = {
            "configurable": {
                "thread_id": scoped_thread_id,
                "tenant_id": verified_tenant_id,
                "db": db,
            },
            "metadata": {
                "tenant_id": verified_tenant_id,
                "raw_thread_id": raw_thread_id,
                "scoped_thread_id": scoped_thread_id,
                "is_resume": decision is not None,
            },
        }

        if decision is not None:
            snapshot = await graph.aget_state(config)
            checkpoint_tenant_id = (
                (snapshot.config or {}).get("configurable", {}) or {}
            ).get("tenant_id")

            tasks = getattr(snapshot, "tasks", None) or []
            if len(tasks) == 0:
                print(
                    f"[AgentRouter] Rejected HITL resume (no active interrupted task): {scoped_thread_id}"
                )
                return JSONResponse(
                    status_code=409,
                    content={
                        "message": "No interrupted workflow found for this thread to resume"
                    },
                )

            if checkpoint_tenant_id and checkpoint_tenant_id != verified_tenant_id:
                print(
                    f"[AgentRouter] Rejected HITL resume (cross-tenant mismatch): {scoped_thread_id}"
                )
                return JSONResponse(
                    status_code=403,
                    content={"message": "Forbidden: thread belongs to another tenant"},
                )

        if decision is not None:
            graph_input: Any = Command(resume=decision)
        else:
            trimmed_message = (payload.message or "").strip()
            graph_input = {"messages": [HumanMessage(content=trimmed_message)]}

        result = await graph.ainvoke(graph_input, config)

        created_booking_id: str | None = None
        created_tenant_id: str | None = None

        messages = result.get("messages", []) if isinstance(result, dict) else []
        for msg in reversed(messages):
            if isinstance(msg, ToolMessage) and isinstance(msg.content, str):
                try:
                    parsed = json.loads(msg.content)
                    if isinstance(parsed, dict) and parsed.get("status") == "created":
                        if parsed.get("bookingId"):
                            created_booking_id = str(parsed["bookingId"])
                        if parsed.get("tenantId"):
                            created_tenant_id = str(parsed["tenantId"])
                        break
                except Exception:
                    pass

        interrupt_values: list[Any] = []
        raw_interrupts = result.get("__interrupt__") if isinstance(result, dict) else None
        if isinstance(raw_interrupts, list) and len(raw_interrupts) > 0:
            for item in raw_interrupts:
                interrupt_values.append(getattr(item, "value", item))

        if not interrupt_values:
            latest_snapshot = await graph.aget_state(config)
            for task in getattr(latest_snapshot, "tasks", None) or []:
                for intr in getattr(task, "interrupts", None) or []:
                    interrupt_values.append(getattr(intr, "value", intr))

        if len(interrupt_values) > 0:
            print(
                f"[AgentRouter] Agent turn paused at HITL interrupt -> thread={scoped_thread_id}"
            )
            return JSONResponse(
                status_code=200,
                content={
                    "thread_id": scoped_thread_id,
                    "status": "interrupted",
                    "interrupts": interrupt_values,
                    "reply": "",
                },
            )

        last_msg = messages[-1] if messages else None
        reply = (
            last_msg.content
            if isinstance(last_msg, AIMessage) and isinstance(last_msg.content, str)
            else ""
        )

        response_body: dict[str, Any] = {
            "thread_id": scoped_thread_id,
            "status": "completed",
            "interrupts": [],
            "reply": reply,
        }
        if created_booking_id:
            response_body["booking_id"] = created_booking_id
        if created_tenant_id:
            response_body["tenant_id"] = created_tenant_id

        print(
            f"[AgentRouter] Agent turn completed -> thread={scoped_thread_id}, booking_id={created_booking_id}"
        )
        return JSONResponse(status_code=200, content=response_body)
    except Exception as exc:
        print(
            f"[AgentRouter] Failed to process agent turn (thread={scoped_thread_id_for_error}): {exc}"
        )
        return JSONResponse(
            status_code=500,
            content={"message": "Failed to process agent turn"},
        )