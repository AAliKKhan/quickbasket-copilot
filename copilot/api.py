"""FastAPI backend for the QuickBasket support copilot bonus."""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel

from copilot.auth import DEFAULT_SESSION_TTL_SECONDS, StaffAuth
from copilot.config import get_model
from copilot.logs import summarize_logs
from copilot.service import (
    ApprovalPendingError,
    ChatService,
    InvalidDecisionError,
    NoPendingApprovalError,
    normalize_decision,
)
from copilot.store import Store

DEFAULT_LOG_PATH = os.environ.get(
    "COPILOT_LOG_PATH",
    "/tmp/copilot.jsonl" if os.environ.get("VERCEL") else "logs/copilot.jsonl",
)
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
STAFF_SESSION_COOKIE = "staff_session"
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


class _Backend:
    def __init__(
        self,
        model: BaseChatModel | None,
        store: Store | None,
        log_path: str | Path,
    ) -> None:
        self._model = model
        self._store = store
        self.log_path = Path(log_path)
        self._service: ChatService | None = None
        self._store_lock = threading.Lock()
        self._service_lock = threading.Lock()

    def store(self) -> Store:
        with self._store_lock:
            if self._store is None:
                self._store = Store()
            return self._store

    def service(self) -> ChatService:
        with self._service_lock:
            if self._service is None:
                model = self._model if self._model is not None else get_model()
                self._service = ChatService(model, self.store(), self.log_path)
            return self._service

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


def create_app(
    model: BaseChatModel | None = None,
    store: Store | None = None,
    log_path: str | Path = DEFAULT_LOG_PATH,
    staff_auth: StaffAuth | None = None,
) -> FastAPI:
    """Create one API app with its own backend state."""
    app = FastAPI(title="QuickBasket Support Copilot API", version="1.0.0")
    backend = _Backend(model=model, store=store, log_path=log_path)
    auth = staff_auth if staff_auth is not None else StaffAuth.from_env()
    app.state.backend = backend
    app.state.staff_auth = auth

    def require_staff(request: Request) -> str:
        username = auth.verify_session(request.cookies.get(STAFF_SESSION_COOKIE))
        if username is None:
            raise HTTPException(status_code=401, detail="Staff login required.")
        return username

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

    @app.get("/refunds")
    def refunds(_staff: str = Depends(require_staff)) -> list[dict[str, Any]]:
        try:
            return backend.store().list_refunds()
        except RuntimeError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error

    @app.get("/logs/summary")
    def logs_summary(_staff: str = Depends(require_staff)) -> dict[str, int]:
        return summarize_logs(backend.log_path)

    return app


app = create_app()
