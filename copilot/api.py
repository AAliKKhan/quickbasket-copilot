"""FastAPI backend for the QuickBasket support copilot bonus."""

from __future__ import annotations

import asyncio
import json
import os
import re
import threading
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import (
    FileResponse,
    RedirectResponse,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles
from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.base import BaseCheckpointSaver
from pydantic import BaseModel

from copilot.auth import DEFAULT_SESSION_TTL_SECONDS, StaffAuth
from copilot.config import get_embeddings, get_model, get_vector_client
from copilot.customer_agent import (
    EMPTY_REPLY,
    build_customer_agent,
    chat_once,
    check_login,
    create_customer_ticket,
    load_customers,
)
from copilot.customer_state import (
    CustomerStateStore,
    InMemoryCustomerStateStore,
    PostgresCustomerStateStore,
    configured_database_url,
)
from copilot.knowledge import DEFAULT_COLLECTION, HelpSearch
from copilot.logs import log_event, summarize_logs
from copilot.safety import mask_pii
from copilot.service import (
    APOLOGY,
    ApprovalPendingError,
    ChatService,
    InvalidDecisionError,
    NoPendingApprovalError,
    normalize_decision,
)
from copilot.store import Store, configured_db_path
from copilot.tickets import (
    TicketDesk,
    approve_refund_ticket,
    detect_handover,
    reject_refund_ticket,
    reply_timing,
)

DEFAULT_LOG_PATH = os.environ.get(
    "COPILOT_LOG_PATH",
    "/tmp/copilot.jsonl" if os.environ.get("VERCEL") else "logs/copilot.jsonl",
)
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
STAFF_SESSION_COOKIE = "staff_session"
CUSTOMER_SESSION_COOKIE = "customer_session"
STREAM_CHUNK_CHARS = 12
STREAM_CHUNK_DELAY_SECONDS = 0.03
STREAM_HEARTBEAT_SECONDS = 10.0
INVALID_LOGIN_DETAIL = "Invalid username or password."
UNCONFIGURED_LOGIN_DETAIL = "Staff login is not configured."


class ChatRequest(BaseModel):
    thread_id: str
    message: str


class LoginRequest(BaseModel):
    username: str
    password: str


class ApproveRequest(BaseModel):
    thread_id: str
    decision: str
    reason: str | None = ""


class StaffReplyRequest(BaseModel):
    text: str


class StaffRejectRequest(BaseModel):
    reason: str


class CustomerLoginRequest(BaseModel):
    customer_id: str
    last4: str


class CustomerChatRequest(BaseModel):
    chat_id: str
    message: str


MESSAGE_WINDOW_SECONDS = 600.0
LOGIN_WINDOW_SECONDS = 600.0
MAX_LOGIN_FAILURES = 5
WRONG_LOGIN_DETAIL = "Wrong customer ID or digits."
LOGIN_LOCKED_DETAIL = "Too many login attempts. Please try again later."
CHAT_LIMITED_DETAIL = "You have sent too many messages. Please wait a few minutes and try again."
CUSTOMER_LOGIN_REQUIRED_DETAIL = "Customer login required."
FOOTER_SENTENCE = "Our team replies within 24 hours."


def _ticket_action_response(result: dict[str, Any]) -> dict[str, Any]:
    if result.get("ok"):
        return result
    message = str(result.get("error") or "Ticket action failed.")
    status_code = 404 if "was not found" in message else 400
    raise HTTPException(status_code=status_code, detail=message)


def _configured_max_messages(value: int | None) -> int:
    if value is not None:
        return max(0, int(value))
    raw = os.environ.get("MAX_MESSAGES_PER_10_MIN", "20").strip()
    try:
        return max(0, int(raw))
    except ValueError:
        return 20


def _configured_min_score() -> float:
    raw = os.environ.get("MIN_SCORE", "0.6").strip()
    try:
        return float(raw)
    except ValueError:
        return 0.6


def _bearer_token(request: Request) -> str | None:
    header = request.headers.get("authorization") or ""
    parts = header.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token or None


def _customer_token(request: Request) -> str | None:
    bearer = _bearer_token(request)
    if bearer is not None:
        return bearer
    return request.cookies.get(CUSTOMER_SESSION_COOKIE) or None


def _handover_summary(message: str, reason: str) -> str:
    clean = mask_pii(message).strip()
    if len(clean) > 200:
        clean = clean[:200]
    if clean:
        return clean
    return {
        "safety": "Customer reported a safety concern.",
        "legal": "Customer reported a legal concern.",
        "asked_for_human": "Customer asked for a human.",
    }.get(reason, "Customer asked for a human.")


def _merge_ticket(
    desk: TicketDesk,
    tool_ticket: Any,
    handover_ticket: dict[str, str] | None,
) -> dict[str, str] | None:
    chosen: Any = None
    if isinstance(tool_ticket, dict) and tool_ticket.get("ticket_id"):
        chosen = tool_ticket
    elif handover_ticket and handover_ticket.get("ticket_id"):
        chosen = handover_ticket
    if not isinstance(chosen, dict):
        return None
    ticket_id = str(chosen.get("ticket_id"))
    status = str(chosen.get("status") or "open")
    stored = desk.get(ticket_id)
    if isinstance(stored, dict) and stored.get("status"):
        status = str(stored["status"])
    return {"ticket_id": ticket_id, "status": status}


def _append_ticket_footer(reply: str, ticket: dict[str, str]) -> str:
    sentence = (
        f"Ticket {ticket['ticket_id']} is {ticket['status']}. {FOOTER_SENTENCE}"
    )
    stripped = reply.rstrip()
    if stripped.endswith(sentence):
        return stripped
    return f"{stripped}\n\n{sentence}"


def _reply_chunks(text: str, target_chars: int = STREAM_CHUNK_CHARS) -> list[str]:
    if not text:
        return []
    tokens = re.findall(r"\S+\s*|\s+", text)
    chunks: list[str] = []
    current = ""
    for token in tokens:
        if current and len(current) + len(token) > target_chars:
            chunks.append(current)
            current = ""
        current += token
        if len(current) >= target_chars:
            chunks.append(current)
            current = ""
    if current:
        chunks.append(current)
    return chunks


def _sse_event(event: str, payload: dict[str, Any]) -> str:
    data = json.dumps(payload, ensure_ascii=False)
    return f"event: {event}\ndata: {data}\n\n"


class _Backend:
    def __init__(
        self,
        model: BaseChatModel | None,
        store: Store | None,
        log_path: str | Path,
        desk: Any = None,
        search: Any = None,
        customers: dict[str, dict[str, Any]] | None = None,
        *,
        max_messages: int = 20,
        customer_state: CustomerStateStore | None = None,
        use_database: bool = False,
    ) -> None:
        self._model = model
        self._store = store
        self._desk = desk
        self._search = search
        self._customers = customers
        self._max_messages = max_messages
        self._customer_state = customer_state
        self._owns_customer_state = False
        self._use_database = use_database
        self.log_path = Path(log_path)
        self._service: ChatService | None = None
        self._customer_agent: Any = None
        self._store_lock = threading.Lock()
        self._service_lock = threading.Lock()
        self._desk_lock = threading.Lock()
        self._search_lock = threading.Lock()
        self._customers_lock = threading.Lock()
        self._customer_lock = threading.Lock()
        self._state_lock = threading.Lock()

    def store(self) -> Store:
        with self._store_lock:
            if self._store is None:
                self._store = Store(db_path=configured_db_path())
            return self._store

    def model(self) -> BaseChatModel:
        if self._model is None:
            self._model = get_model()
        return self._model

    def service(self) -> ChatService:
        with self._service_lock:
            if self._service is None:
                self._service = ChatService(self.model(), self.store(), self.log_path)
            return self._service

    def desk(self) -> TicketDesk:
        with self._desk_lock:
            if self._desk is None:
                self._desk = TicketDesk(configured_db_path())
            return self._desk

    def search(self) -> HelpSearch:
        with self._search_lock:
            if self._search is None:
                collection = (
                    os.environ.get("QDRANT_COLLECTION", DEFAULT_COLLECTION).strip()
                    or DEFAULT_COLLECTION
                )
                self._search = HelpSearch(
                    get_vector_client(),
                    get_embeddings(),
                    collection=collection,
                    min_score=_configured_min_score(),
                )
            return self._search

    def customers(self) -> dict[str, dict[str, Any]]:
        with self._customers_lock:
            if self._customers is None:
                self._customers = load_customers()
            return self._customers

    def customer_state(self) -> CustomerStateStore:
        with self._state_lock:
            if self._customer_state is not None:
                return self._customer_state
            if self._use_database:
                database_url = configured_database_url()
                if database_url is not None:
                    self._customer_state = PostgresCustomerStateStore(
                        database_url,
                        self._max_messages,
                        login_window_seconds=LOGIN_WINDOW_SECONDS,
                        message_window_seconds=MESSAGE_WINDOW_SECONDS,
                        max_login_failures=MAX_LOGIN_FAILURES,
                    )
                    self._owns_customer_state = True
                    return self._customer_state
                log_event(
                    self.log_path,
                    "error",
                    level="WARNING",
                    where="state",
                    error=(
                        "DATABASE_URL is not configured; customer sessions and "
                        "conversation history are process-local."
                    ),
                )
            self._customer_state = InMemoryCustomerStateStore(
                self._max_messages,
                login_window_seconds=LOGIN_WINDOW_SECONDS,
                message_window_seconds=MESSAGE_WINDOW_SECONDS,
                max_login_failures=MAX_LOGIN_FAILURES,
            )
            self._owns_customer_state = True
            return self._customer_state

    def checkpointer(self) -> BaseCheckpointSaver:
        return self.customer_state().checkpointer()

    def close(self) -> None:
        with self._state_lock:
            state = self._customer_state
            owns_state = self._owns_customer_state
        if state is not None and owns_state:
            state.close()

    def customer_agent(self) -> Any:
        with self._customer_lock:
            if self._customer_agent is None:
                self._customer_agent = build_customer_agent(
                    self.model(),
                    self.store(),
                    self.desk(),
                    self.search(),
                    self.customers(),
                    checkpointer=self.checkpointer(),
                    log_path=self.log_path,
                )
            return self._customer_agent

    def pending_refunds(self) -> list[dict[str, Any]]:
        with self._service_lock:
            service = self._service
        if service is None:
            return []
        return service.list_pending_refunds()

    def approve(
        self, thread_id: str, decision: str, reason: str | None
    ) -> dict[str, Any]:
        with self._service_lock:
            service = self._service
        if service is None:
            normalize_decision(decision)
            raise NoPendingApprovalError(
                "There is no refund waiting for staff approval in this chat."
            )
        return service.approve(thread_id, decision, reason)


def _execute_customer_chat(
    backend: _Backend, customer_id: str, chat_id: str, message: str
) -> dict[str, Any]:
    thread_id = f"{customer_id}:{chat_id}"
    handover_ticket: dict[str, str] | None = None
    reason = detect_handover(message)
    if reason:
        try:
            created = create_customer_ticket(
                backend.desk(),
                backend.model(),
                backend.customers(),
                customer_id,
                reason,
                _handover_summary(message, reason),
                chat_summary=message,
                log_path=backend.log_path,
                thread_id=thread_id,
                escalated=True,
                triage_text=message,
            )
        except Exception as error:
            log_event(
                backend.log_path,
                "error",
                level="ERROR",
                where="ticket",
                error=f"{type(error).__name__}: {error}",
                customer_id=customer_id,
                thread_id=thread_id,
            )
            created = None
        if isinstance(created, dict) and created.get("ok"):
            handover_ticket = {
                "ticket_id": str(created.get("ticket_id", "")),
                "status": str(created.get("status", "open")),
            }
    try:
        result = chat_once(
            backend.customer_agent(),
            customer_id,
            chat_id,
            message,
            ticket=handover_ticket,
        )
    except Exception as error:
        log_event(
            backend.log_path,
            "error",
            level="ERROR",
            where="model",
            error=f"{type(error).__name__}: {error}",
            customer_id=customer_id,
            thread_id=thread_id,
        )
        log_event(
            backend.log_path,
            "message_out",
            customer_id=customer_id,
            thread_id=thread_id,
            text=APOLOGY,
        )
        result = {"reply": APOLOGY, "sources": [], "ticket": None}
    reply = result.get("reply")
    if not isinstance(reply, str) or not reply.strip():
        reply = EMPTY_REPLY
    ticket = _merge_ticket(backend.desk(), result.get("ticket"), handover_ticket)
    if ticket is not None:
        reply = _append_ticket_footer(reply, ticket)
    sources = list(result.get("sources") or [])
    payload = {
        "chat_id": chat_id,
        "reply": reply,
        "sources": sources,
        "ticket": ticket,
    }
    try:
        backend.customer_state().append_exchange(
            customer_id,
            chat_id,
            message,
            reply,
            sources=sources,
            ticket=ticket,
        )
    except Exception as error:
        log_event(
            backend.log_path,
            "error",
            level="ERROR",
            where="history",
            error=f"{type(error).__name__}: {error}",
            customer_id=customer_id,
            thread_id=thread_id,
        )
    return payload


async def _stream_customer_chat(
    backend: _Backend, customer_id: str, chat_id: str, message: str
) -> AsyncIterator[str]:
    task = asyncio.create_task(
        asyncio.to_thread(
            _execute_customer_chat, backend, customer_id, chat_id, message
        )
    )
    try:
        while not task.done():
            done, _ = await asyncio.wait({task}, timeout=STREAM_HEARTBEAT_SECONDS)
            if not done:
                yield ": keep-alive\n\n"
        result = task.result()
    except Exception as error:
        log_event(
            backend.log_path,
            "error",
            level="ERROR",
            where="stream",
            error=f"{type(error).__name__}: {error}",
            customer_id=customer_id,
            thread_id=f"{customer_id}:{chat_id}",
        )
        yield _sse_event(
            "error", {"detail": "Could not stream the reply. Please try again."}
        )
        return
    chunks = _reply_chunks(str(result["reply"]))
    for index, chunk in enumerate(chunks):
        yield _sse_event("delta", {"text": chunk})
        if index < len(chunks) - 1:
            await asyncio.sleep(STREAM_CHUNK_DELAY_SECONDS)
    yield _sse_event("done", result)


def create_app(
    model: BaseChatModel | None = None,
    store: Store | None = None,
    desk: TicketDesk | str | Path | None = None,
    search: HelpSearch | StaffAuth | None = None,
    customers: dict[str, dict[str, Any]] | StaffAuth | None = None,
    log_path: str | Path = DEFAULT_LOG_PATH,
    frontend_origin: str | None = None,
    max_messages: int | None = None,
    staff_auth: StaffAuth | None = None,
    customer_state: CustomerStateStore | None = None,
) -> FastAPI:
    """Create one API app with its own backend state."""
    if isinstance(desk, (str, Path)):
        log_path = desk
        desk = None
    if isinstance(search, StaffAuth):
        staff_auth = search
        search = None
    if isinstance(customers, StaffAuth):
        staff_auth = customers
        customers = None
    load_dotenv()
    use_database = (
        customer_state is None
        and all(
            value is None
            for value in (
                model,
                store,
                desk,
                search,
                customers,
                staff_auth,
                frontend_origin,
                max_messages,
            )
        )
        and log_path == DEFAULT_LOG_PATH
    )
    app = FastAPI(title="QuickBasket Support Copilot API", version="1.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            frontend_origin
            or os.environ.get("FRONTEND_ORIGIN", "http://localhost:3000").strip()
            or "http://localhost:3000"
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    backend = _Backend(
        model=model,
        store=store,
        log_path=log_path,
        desk=desk if desk is not None else None,
        search=search if search is not None else None,
        customers=customers if isinstance(customers, dict) else None,
        max_messages=_configured_max_messages(max_messages),
        customer_state=customer_state,
        use_database=use_database,
    )
    auth = staff_auth if staff_auth is not None else StaffAuth.from_env()
    app.state.backend = backend
    app.state.staff_auth = auth
    app.router.add_event_handler("shutdown", backend.close)

    def require_staff(request: Request) -> str:
        username = auth.verify_session(request.cookies.get(STAFF_SESSION_COOKIE))
        if username is None:
            raise HTTPException(status_code=401, detail="Staff login required.")
        return username

    def require_customer(request: Request) -> str:
        customer_id = backend.customer_state().customer_for(_customer_token(request))
        if customer_id is None:
            raise HTTPException(
                status_code=401, detail=CUSTOMER_LOGIN_REQUIRED_DETAIL
            )
        return customer_id

    def cookie_is_secure(request: Request) -> bool:
        return request.url.scheme == "https" or bool(os.environ.get("VERCEL"))

    app.mount(
        "/static",
        StaticFiles(directory=FRONTEND_DIR, check_dir=False),
        name="static",
    )

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(TEMPLATES_DIR / "index.html")

    @app.get("/staff", include_in_schema=False)
    def staff_page(request: Request) -> Response:
        if auth.verify_session(request.cookies.get(STAFF_SESSION_COOKIE)) is None:
            return RedirectResponse("/staff/login", status_code=303)
        return FileResponse(TEMPLATES_DIR / "staff.html")

    @app.get("/staff/login", include_in_schema=False)
    def staff_login_page(request: Request) -> Response:
        if auth.verify_session(request.cookies.get(STAFF_SESSION_COOKIE)) is not None:
            return RedirectResponse("/staff", status_code=303)
        return FileResponse(TEMPLATES_DIR / "login.html")

    @app.post("/auth/login")
    def login(request: Request, response: Response, payload: LoginRequest) -> dict[str, str]:
        if not auth.configured:
            raise HTTPException(status_code=503, detail=UNCONFIGURED_LOGIN_DETAIL)
        username = auth.verify_credentials(payload.username, payload.password)
        if username is None:
            raise HTTPException(status_code=401, detail=INVALID_LOGIN_DETAIL)
        token = auth.issue_session(username)
        response.set_cookie(
            key=STAFF_SESSION_COOKIE,
            value=token,
            max_age=DEFAULT_SESSION_TTL_SECONDS,
            path="/",
            httponly=True,
            samesite="lax",
            secure=cookie_is_secure(request),
        )
        return {"username": username}

    @app.post("/auth/logout")
    def logout(request: Request, response: Response) -> dict[str, bool]:
        response.delete_cookie(
            key=STAFF_SESSION_COOKIE,
            path="/",
            httponly=True,
            samesite="lax",
            secure=cookie_is_secure(request),
        )
        return {"ok": True}

    @app.get("/auth/me")
    def me(username: str = Depends(require_staff)) -> dict[str, str]:
        return {"username": username}

    @app.post("/chat")
    def chat(request: ChatRequest) -> dict[str, Any]:
        try:
            return backend.service().chat(request.thread_id, request.message)
        except ApprovalPendingError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        except RuntimeError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error

    @app.post("/approve")
    def approve(
        request: ApproveRequest, _staff: str = Depends(require_staff)
    ) -> dict[str, Any]:
        try:
            return backend.approve(request.thread_id, request.decision, request.reason)
        except InvalidDecisionError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        except NoPendingApprovalError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        except RuntimeError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error

    @app.get("/pending-refunds")
    def pending_refunds(_staff: str = Depends(require_staff)) -> list[dict[str, Any]]:
        return backend.pending_refunds()

    @app.get("/tickets")
    def tickets(_staff: str = Depends(require_staff)) -> list[dict[str, Any]]:
        try:
            return backend.store().list_tickets()
        except RuntimeError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error

    @app.get("/staff/tickets")
    def staff_tickets(_staff: str = Depends(require_staff)) -> list[dict[str, Any]]:
        desk = backend.desk()
        return [
            {**ticket, **reply_timing(ticket)}
            for ticket in desk.open_tickets()
        ]

    @app.post("/staff/tickets/{ticket_id}/reply")
    def staff_ticket_reply(
        ticket_id: str,
        payload: StaffReplyRequest,
        _staff: str = Depends(require_staff),
    ) -> dict[str, Any]:
        text = payload.text.strip()
        if not text:
            raise HTTPException(status_code=400, detail="Reply text is required.")
        return _ticket_action_response(backend.desk().reply(ticket_id, text))

    @app.post("/staff/tickets/{ticket_id}/approve")
    def staff_ticket_approve(
        ticket_id: str,
        _staff: str = Depends(require_staff),
    ) -> dict[str, Any]:
        return _ticket_action_response(
            approve_refund_ticket(backend.desk(), backend.store(), ticket_id)
        )

    @app.post("/staff/tickets/{ticket_id}/reject")
    def staff_ticket_reject(
        ticket_id: str,
        payload: StaffRejectRequest,
        _staff: str = Depends(require_staff),
    ) -> dict[str, Any]:
        return _ticket_action_response(
            reject_refund_ticket(backend.desk(), ticket_id, payload.reason)
        )

    @app.get("/refunds")
    def refunds(_staff: str = Depends(require_staff)) -> list[dict[str, Any]]:
        try:
            return backend.store().list_refunds()
        except RuntimeError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error

    @app.get("/logs/summary")
    def logs_summary(_staff: str = Depends(require_staff)) -> dict[str, int]:
        return summarize_logs(backend.log_path)

    @app.get("/api/health")
    def customer_health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/login")
    def customer_login(
        request: Request, response: Response, payload: CustomerLoginRequest
    ) -> dict[str, str]:
        customer_id = payload.customer_id.strip()
        customer_store = backend.customer_state()
        if customer_store.login_locked(customer_id):
            log_event(
                backend.log_path,
                "rate_limited",
                level="WARNING",
                customer_id=customer_id,
                where="login",
            )
            raise HTTPException(status_code=429, detail=LOGIN_LOCKED_DETAIL)
        customers_map = backend.customers()
        if not check_login(customers_map, customer_id, payload.last4):
            customer_store.record_failure(customer_id)
            log_event(
                backend.log_path,
                "login",
                level="WARNING",
                customer_id=customer_id,
                ok=False,
            )
            raise HTTPException(status_code=401, detail=WRONG_LOGIN_DETAIL)
        customer_store.clear_failures(customer_id)
        token = customer_store.issue(customer_id)
        response.set_cookie(
            key=CUSTOMER_SESSION_COOKIE,
            value=token,
            max_age=DEFAULT_SESSION_TTL_SECONDS,
            path="/",
            httponly=True,
            samesite="lax",
            secure=True,
        )
        record = customers_map.get(customer_id, {})
        log_event(
            backend.log_path,
            "login",
            customer_id=customer_id,
            ok=True,
        )
        return {
            "token": token,
            "customer_id": customer_id,
            "name": str(record.get("name", "")),
        }

    @app.get("/api/session")
    def customer_session(
        customer_id: str = Depends(require_customer),
    ) -> dict[str, str]:
        record = backend.customers().get(customer_id, {})
        return {
            "customer_id": customer_id,
            "name": str(record.get("name", "")),
        }

    @app.post("/api/logout")
    def customer_logout(
        request: Request, response: Response, _customer: str = Depends(require_customer)
    ) -> dict[str, bool]:
        backend.customer_state().revoke(_customer_token(request))
        response.delete_cookie(
            key=CUSTOMER_SESSION_COOKIE,
            path="/",
            httponly=True,
            samesite="lax",
            secure=cookie_is_secure(request),
        )
        return {"ok": True}

    @app.post("/api/chat")
    def customer_chat(
        payload: CustomerChatRequest, customer_id: str = Depends(require_customer)
    ) -> dict[str, Any]:
        chat_id = payload.chat_id.strip()
        if not chat_id:
            raise HTTPException(status_code=400, detail="chat_id is required.")
        thread_id = f"{customer_id}:{chat_id}"
        if not backend.customer_state().allow_message(customer_id):
            log_event(
                backend.log_path,
                "rate_limited",
                level="WARNING",
                customer_id=customer_id,
                thread_id=thread_id,
            )
            raise HTTPException(status_code=429, detail=CHAT_LIMITED_DETAIL)
        return _execute_customer_chat(
            backend, customer_id, chat_id, payload.message
        )

    @app.post("/api/chat/stream")
    async def customer_chat_stream(
        payload: CustomerChatRequest, customer_id: str = Depends(require_customer)
    ) -> StreamingResponse:
        chat_id = payload.chat_id.strip()
        if not chat_id:
            raise HTTPException(status_code=400, detail="chat_id is required.")
        thread_id = f"{customer_id}:{chat_id}"
        if not backend.customer_state().allow_message(customer_id):
            log_event(
                backend.log_path,
                "rate_limited",
                level="WARNING",
                customer_id=customer_id,
                thread_id=thread_id,
            )
            raise HTTPException(status_code=429, detail=CHAT_LIMITED_DETAIL)
        return StreamingResponse(
            _stream_customer_chat(
                backend, customer_id, chat_id, payload.message
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
            },
        )

    @app.get("/api/conversations/latest")
    def customer_latest_conversation(
        customer_id: str = Depends(require_customer),
    ) -> dict[str, Any]:
        try:
            return backend.customer_state().latest_conversation(customer_id)
        except Exception as error:
            log_event(
                backend.log_path,
                "error",
                level="ERROR",
                where="history",
                error=f"{type(error).__name__}: {error}",
                customer_id=customer_id,
            )
            raise HTTPException(
                status_code=503, detail="Could not load conversation history."
            ) from error

    @app.get("/api/tickets")
    def customer_tickets(
        customer_id: str = Depends(require_customer),
    ) -> dict[str, list[dict[str, Any]]]:
        return {"tickets": backend.desk().for_customer(customer_id)}

    return app


app = create_app()
