from fastapi import FastAPI, HTTPException, Depends, status, BackgroundTasks, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from pydantic import BaseModel, validator
from datetime import datetime, timezone, timedelta
from apscheduler.schedulers.background import BackgroundScheduler
import requests
import bcrypt
import jwt
import os
import socket
import ssl
import secrets
import smtplib
import logging
import time
import uuid
import json
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional
from urllib.parse import parse_qsl, urlsplit, urlunsplit

import asyncio
import httpx
try:
    # Supports `uvicorn main:app` when /app is the backend directory.
    from checkers import check_http, check_tcp, check_dns, check_ping
    from services.anomaly_detector import (
        anomaly_detector,
        extract_baseline_samples_from_rows,
        extract_latency_ms,
    )
    from services.ai_triage import triage_incident
except ModuleNotFoundError:
    # Supports package imports such as `backend.main` from the project root.
    from .checkers import check_http, check_tcp, check_dns, check_ping
    from .services.anomaly_detector import (
        anomaly_detector,
        extract_baseline_samples_from_rows,
        extract_latency_ms,
    )
    from .services.ai_triage import triage_incident
from dotenv import load_dotenv
from sqlalchemy.orm import Session
from sqlalchemy import text, delete
from sqlalchemy.exc import IntegrityError

load_dotenv()
load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")

def require_environment_variable(name: str) -> str:
    value = os.getenv(name)
    if value is None or not value.strip():
        raise RuntimeError(
            f"Fatal configuration error: required environment variable {name} is missing or empty. "
            "Set it in the process environment or backend/.env before starting PulseWatch."
        )
    return value.strip()

AGENT_AUTH_TOKEN = require_environment_variable("AGENT_AUTH_TOKEN")
JWT_SECRET_KEY = require_environment_variable("JWT_SECRET_KEY")
ALLOWED_ORIGINS_RAW = require_environment_variable("ALLOWED_ORIGINS")

from database import engine, init_db, get_db, SessionLocal, User, OTPCode, Server, NotificationChannel, HealthCheck, MetricRaw, MetricHourly, Incident
from cors_config import CorsConfigurationError, normalize_origin, parse_allowed_origins
from target_security import UnsafeTargetError, validate_and_resolve_target
from auth_security import InMemoryRateLimiter, validate_password_policy

try:
    ALLOWED_ORIGINS = parse_allowed_origins(ALLOWED_ORIGINS_RAW)
except CorsConfigurationError as exc:
    raise RuntimeError(f"Fatal configuration error: invalid ALLOWED_ORIGINS: {exc}") from exc

ssl_alerts_dispatched: dict[int, set[int]] = {}

# Outbound alert delivery tuning.
# TLS verification stays enabled unless an operator explicitly opts out with
# ALERT_HTTP_VERIFY=false (only for internal endpoints using self-signed certs).
ALERT_HTTP_VERIFY = os.getenv("ALERT_HTTP_VERIFY", "true").strip().lower() not in {"0", "false", "no", "off"}
ALERT_DISPATCH_ATTEMPTS = 3
ALERT_DISPATCH_BACKOFF_SECONDS = 1.0
DISCORD_FIELD_CHAR_LIMIT = 1024

class ConnectionManager:
    def __init__(self):
        self.active_connections: dict[int, list[WebSocket]] = {}

    async def connect(self, user_id: int, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.setdefault(user_id, []).append(websocket)
        total_connections = sum(len(connections) for connections in self.active_connections.values())
        print(f"[WEBSOCKET] User #{user_id} connected. Total active connections: {total_connections}", flush=True)

    def disconnect(self, user_id: int, websocket: WebSocket):
        user_connections = self.active_connections.get(user_id, [])
        if websocket in user_connections:
            user_connections.remove(websocket)
        if not user_connections:
            self.active_connections.pop(user_id, None)
        total_connections = sum(len(connections) for connections in self.active_connections.values())
        print(f"[WEBSOCKET] User #{user_id} disconnected. Total active connections: {total_connections}", flush=True)

    def connected_user_ids(self) -> list[int]:
        return list(self.active_connections.keys())

    async def send_to_user(self, user_id: int, message: dict):
        user_connections = list(self.active_connections.get(user_id, []))
        if not user_connections:
            return
        disconnected = []
        for connection in user_connections:
            try:
                await connection.send_json(message)
            except Exception:
                disconnected.append(connection)
        for connection in disconnected:
            self.disconnect(user_id, connection)

ws_manager = ConnectionManager()

def extract_ssl_expiry(connect_host: str, server_hostname: str, port: int = 443, timeout: float = 4.0) -> tuple[Optional[str], Optional[int], Optional[str]]:
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((connect_host, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=server_hostname) as ssock:
                cert = ssock.getpeercert()
                if not cert or "notAfter" not in cert:
                    return None, None, None
                not_after_str = cert["notAfter"]
                expiry_dt = datetime.strptime(not_after_str, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
                now = datetime.now(timezone.utc)
                days_left = (expiry_dt - now).days
                return expiry_dt.isoformat(), days_left, None
    except ssl.SSLCertVerificationError as e:
        return None, 0, str(e)
    except ssl.SSLError as e:
        return None, 0, str(e)
    except Exception as e:
        err_msg = str(e)
        if "ssl" in err_msg.lower() or "certificate" in err_msg.lower():
            return None, 0, err_msg
        return None, None, None


ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 1
SESSION_COOKIE_NAME = "pulsewatch_session"
AUTH_RATE_LIMIT = 5
AUTH_RATE_WINDOW_SECONDS = 300
auth_rate_limiter = InMemoryRateLimiter(AUTH_RATE_LIMIT, AUTH_RATE_WINDOW_SECONDS)
logger = logging.getLogger("pulsewatch")

def decode_access_token(token: str) -> tuple[int, int]:
    payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[ALGORITHM])
    user_id = payload.get("user_id")
    session_version = payload.get("session_version")
    if user_id is None or session_version is None:
        raise jwt.InvalidTokenError("Token is missing required claims")
    return int(user_id), int(session_version)

def set_session_cookie(response: Response, user: User) -> None:
    token = create_access_token(user.id, user.username, user.session_version)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=True,
        # The frontend and API are deployed on different sites (for example,
        # Vercel and Render), so the session cookie must be explicitly allowed
        # in cross-site requests. Secure is required by browsers for SameSite=None.
        samesite="none",
        max_age=ACCESS_TOKEN_EXPIRE_HOURS * 3600,
        path="/",
    )

def auth_rate_key(request: Request, action: str) -> str:
    client_ip = request.client.host if request.client else "unknown"
    return f"{action}:{client_ip}"

def enforce_rate_limit(request: Request, action: str, record_attempt: bool = True) -> None:
    key = auth_rate_key(request, action)
    retry_after = auth_rate_limiter.retry_after(key)
    if retry_after is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many attempts. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )
    if record_attempt:
        auth_rate_limiter.record(key)

def record_auth_failure(request: Request, action: str) -> None:
    auth_rate_limiter.record(auth_rate_key(request, action))

def clear_auth_failures(request: Request, action: str) -> None:
    auth_rate_limiter.reset(auth_rate_key(request, action))

def masked_internal_error(context: str, exc: Exception) -> HTTPException:
    correlation_id = str(uuid.uuid4())
    logger.error(
        "%s correlation_id=%s",
        context,
        correlation_id,
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    return HTTPException(
        status_code=500,
        detail=f"An unexpected server error occurred. Reference: {correlation_id}",
    )

app = FastAPI()

@app.exception_handler(Exception)
async def handle_unexpected_exception(request: Request, exc: Exception):
    correlation_id = str(uuid.uuid4())
    logger.exception(
        "Unhandled application error correlation_id=%s method=%s path=%s",
        correlation_id,
        request.method,
        request.url.path,
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected server error occurred", "correlation_id": correlation_id},
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

scheduler = BackgroundScheduler()
SCHEDULER_LOCK_ID = 781245903
scheduler_lock_connection = None
scheduler_lock_acquired = False


def acquire_scheduler_lock() -> bool:
    """Allow only one scheduler leader when multiple app processes share Postgres."""
    global scheduler_lock_connection, scheduler_lock_acquired

    if engine.url.get_backend_name() != "postgresql":
        print(
            "[SCHEDULER] Database advisory locking is unavailable for this backend. "
            "The production container is intentionally configured with one Uvicorn worker.",
            flush=True,
        )
        scheduler_lock_acquired = True
        return True

    connection = None
    try:
        connection = engine.raw_connection()
        cursor = connection.cursor()
        cursor.execute("SELECT pg_try_advisory_lock(%s)", (SCHEDULER_LOCK_ID,))
        acquired = bool(cursor.fetchone()[0])
        cursor.close()
        if acquired:
            scheduler_lock_connection = connection
            scheduler_lock_acquired = True
            print("[SCHEDULER] Acquired PostgreSQL scheduler leader lock.", flush=True)
            return True

        connection.close()
        connection = None
        print("[SCHEDULER] Another process owns the scheduler leader lock; scheduler disabled here.", flush=True)
        return False
    except Exception as exc:
        if connection is not None:
            connection.close()
        if scheduler_lock_connection is not None:
            scheduler_lock_connection.close()
            scheduler_lock_connection = None
        print(f"[SCHEDULER] Failed to acquire leader lock; scheduler disabled: {exc}", flush=True)
        return False


def release_scheduler_lock() -> None:
    global scheduler_lock_connection, scheduler_lock_acquired
    if scheduler_lock_connection is None:
        scheduler_lock_acquired = False
        return
    try:
        cursor = scheduler_lock_connection.cursor()
        cursor.execute("SELECT pg_advisory_unlock(%s)", (SCHEDULER_LOCK_ID,))
        cursor.close()
    except Exception as exc:
        print(f"[SCHEDULER] Failed to release leader lock cleanly: {exc}", flush=True)
    finally:
        scheduler_lock_connection.close()
        scheduler_lock_connection = None
        scheduler_lock_acquired = False

@app.on_event("startup")
def startup_event():
    init_db()
    if acquire_scheduler_lock() and not scheduler.running:
        scheduler.start()
        print(f"[SCHEDULER] APScheduler background monitoring worker started successfully at {datetime.now(timezone.utc).isoformat()}.", flush=True)

@app.on_event("shutdown")
def shutdown_event():
    if scheduler.running:
        scheduler.shutdown(wait=False)
        print(f"[SCHEDULER] APScheduler background worker stopped at {datetime.now(timezone.utc).isoformat()}.", flush=True)
    if scheduler_lock_acquired:
        release_scheduler_lock()

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    request_origin = websocket.headers.get("origin")
    try:
        normalized_origin = normalize_origin(request_origin)
    except CorsConfigurationError:
        await websocket.close(code=4403, reason="Origin not allowed")
        return
    if normalized_origin not in ALLOWED_ORIGINS:
        await websocket.close(code=4403, reason="Origin not allowed")
        return

    token = websocket.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        await websocket.close(code=4401, reason="Authentication cookie required")
        return

    db = SessionLocal()
    try:
        user_id, token_session_version = decode_access_token(token)
        user = db.query(User).filter(User.id == user_id).first()
        if not user or user.session_version != token_session_version:
            await websocket.close(code=4401, reason="Session is no longer valid")
            return
    except (jwt.InvalidTokenError, ValueError, TypeError):
        await websocket.close(code=4401, reason="Invalid or expired authentication token")
        return
    finally:
        db.close()

    await ws_manager.connect(user_id, websocket)
    try:
        db = SessionLocal()
        try:
            servers = db.query(Server).filter(Server.user_id == user_id).all()
            server_payload = [serialize_server_summary(db, s) for s in servers]
            await websocket.send_json({
                "type": "INITIAL_STATE",
                "servers": server_payload,
                "timestamp": datetime.now(timezone.utc).isoformat()
            })
        finally:
            db.close()

        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        ws_manager.disconnect(user_id, websocket)
    except Exception:
        ws_manager.disconnect(user_id, websocket)


class UserAuth(BaseModel):
    username: str
    password: str

class LoginVerify(BaseModel):
    username: str
    otp_code: str

class Toggle2FA(BaseModel):
    is_2fa_enabled: Optional[bool] = None
    current_password: Optional[str] = None
    otp_code: Optional[str] = None

class RequestOTP(BaseModel):
    action: Optional[str] = "update_settings"

class UpdateEmail(BaseModel):
    email: str
    current_password: Optional[str] = None
    otp_code: Optional[str] = None

class UpdateUsername(BaseModel):
    username: str
    otp_code: str

class UpdatePassword(BaseModel):
    current_password: str
    new_password: str
    otp_code: str

ALLOWED_MONITOR_TYPES = {"http", "head", "tcp", "dns", "smtp", "ssh", "ping", "push"}


def _normalize_monitor_type(value: str) -> str:
    normalized = (value or "").lower().strip()
    if normalized not in ALLOWED_MONITOR_TYPES:
        raise ValueError(f"Monitor type must be one of: {', '.join(sorted(ALLOWED_MONITOR_TYPES))}")
    return normalized


class ServerCreate(BaseModel):
    hostname: str
    server_role: str
    target_address: str
    type: str = "http"
    port: Optional[int] = None
    push_token: Optional[str] = None
    expected_status_code: int = 200
    heartbeat_interval_seconds: Optional[int] = None
    record_type: Optional[str] = "A"
    anomaly_alerts_enabled: bool = True

    @validator("type")
    def validate_monitor_type(cls, value):
        return _normalize_monitor_type(value)

class ServerUpdate(BaseModel):
    is_active: Optional[int] = None
    anomaly_alerts_enabled: Optional[bool] = None
    hostname: Optional[str] = None
    server_role: Optional[str] = None
    target_address: Optional[str] = None
    type: Optional[str] = None
    port: Optional[int] = None
    expected_status_code: Optional[int] = None
    heartbeat_interval_seconds: Optional[int] = None
    record_type: Optional[str] = None
    notification_channel_ids: Optional[list[int]] = None

    @validator("type")
    def validate_monitor_type(cls, value):
        if value is None:
            return None
        return _normalize_monitor_type(value)

class NotificationChannelCreate(BaseModel):
    channel_type: str
    destination_url: str
    is_active: Optional[int] = 1
    server_id: Optional[int] = None

class NotificationChannelUpdate(BaseModel):
    channel_type: Optional[str] = None
    destination_url: Optional[str] = None
    is_active: Optional[int] = None
    server_id: Optional[int] = None

def generate_otp_code() -> str:
    return f"{secrets.randbelow(900000) + 100000}"

def send_actual_otp_email(to_email: str, code: str):
    smtp_email = os.getenv("SMTP_EMAIL")
    smtp_password = os.getenv("SMTP_PASSWORD")
    if smtp_email:
        smtp_email = smtp_email.strip()
    if smtp_password:
        smtp_password = smtp_password.strip()
    
    if not smtp_email or not smtp_password:
        print(f"[MOCK EMAIL FALLBACK] Sent OTP {code} to {to_email} (Configure SMTP_EMAIL and SMTP_PASSWORD in .env)", flush=True)
        return
        
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = "PulseWatch Security Verification Code"
        msg["From"] = smtp_email
        msg["To"] = to_email
        
        text_content = f"Your PulseWatch verification code is: {code}\n\nThis code will expire in 10 minutes."
        html_content = f"""
        <div style="font-family: Arial, sans-serif; background-color: #0f172a; color: #f8fafc; padding: 24px; border-radius: 8px;">
            <h2 style="color: #3b82f6; margin-top: 0;">⚡ PulseWatch Security</h2>
            <p style="font-size: 14px; color: #94a3b8;">Your one-time security verification code is:</p>
            <div style="font-size: 32px; font-weight: bold; letter-spacing: 6px; color: #60a5fa; padding: 12px 0; font-family: monospace;">{code}</div>
            <p style="font-size: 12px; color: #64748b;">This code will expire in 10 minutes. If you did not request this code, please secure your account immediately.</p>
        </div>
        """
        msg.attach(MIMEText(text_content, "plain"))
        msg.attach(MIMEText(html_content, "html"))
        
        try:
            context = ssl.create_default_context()
            server = smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context, timeout=12)
            server.login(smtp_email, smtp_password)
            server.send_message(msg)
            server.quit()
            print(f"[SMTP EMAIL] Successfully delivered OTP {code} to {to_email} via Port 465 (SSL)", flush=True)
        except Exception:
            server = smtplib.SMTP("smtp.gmail.com", 587, timeout=10)
            server.starttls()
            server.login(smtp_email, smtp_password)
            server.send_message(msg)
            server.quit()
            print(f"[SMTP EMAIL] Successfully delivered OTP {code} to {to_email} via Port 587 (TLS)", flush=True)
    except Exception as e:
        print(f"[SMTP ERROR] Failed to send email to {to_email}: {e}", flush=True)

def send_alert_email(to_email: str, alert_data: dict):
    smtp_email = os.getenv("SMTP_EMAIL")
    smtp_password = os.getenv("SMTP_PASSWORD")
    if smtp_email:
        smtp_email = smtp_email.strip()
    if smtp_password:
        smtp_password = smtp_password.strip()
    
    if not smtp_email or not smtp_password:
        print(f"[MOCK EMAIL FALLBACK] Alert to {to_email}: {alert_data.get('message')}", flush=True)
        return
        
    try:
        hostname = alert_data.get("hostname", "Unknown")
        status_str = alert_data.get("status", "UNKNOWN")
        alert_type = alert_data.get("alert_type", "STATE_TRANSITION")
        is_ssl = alert_type == "SSL_EXPIRATION_WARNING"
        is_anomaly = alert_type == "ANOMALY_DEGRADATION"
        is_down = status_str == "DOWN"
        ai_summary = alert_data.get("ai_summary")
        ai_suggested_action = alert_data.get("ai_suggested_action")
        
        if is_ssl:
            status_color = "#f59e0b"
            badge_text = "SSL CERTIFICATE EXPIRATION WARNING"
            subject_str = f"PulseWatch [SSL EXPIRING]: Server {hostname} certificate expires in {alert_data.get('ssl_days_remaining')} days"
            detail_html = f"""
                <div style="margin-bottom: 6px;"><strong style="color: #94a3b8;">Hostname:</strong> {hostname}</div>
                <div style="margin-bottom: 6px;"><strong style="color: #94a3b8;">Target Address:</strong> {alert_data.get('target_address', 'N/A')}</div>
                <div style="margin-bottom: 6px;"><strong style="color: #94a3b8;">SSL Expiry Date:</strong> <span style="color: #f59e0b; font-weight: bold;">{alert_data.get('ssl_expiry_date', 'N/A')}</span></div>
                <div style="margin-bottom: 6px;"><strong style="color: #94a3b8;">Days Remaining:</strong> <span style="color: #f59e0b; font-weight: bold;">{alert_data.get('ssl_days_remaining', 'N/A')} day(s)</span></div>
                <div><strong style="color: #94a3b8;">Timestamp:</strong> {alert_data.get('timestamp', '')}</div>
            """
            title_html = f"SSL Certificate Expiring Soon for '{hostname}'"
            text_content = f"PulseWatch SSL Alert: Server '{hostname}' certificate expires in {alert_data.get('ssl_days_remaining')} day(s) on {alert_data.get('ssl_expiry_date')}.\nTarget: {alert_data.get('target_address', 'N/A')}\nTimestamp: {alert_data.get('timestamp', '')}\n"
        elif is_anomaly:
            status_color = "#f59e0b"
            badge_text = "DEGRADED / ANOMALY DETECTED"
            subject_str = f"PulseWatch [DEGRADED]: Anomaly detected on {hostname}"
            detail_html = f"""
                <div style="margin-bottom: 6px;"><strong style="color: #94a3b8;">Hostname:</strong> {hostname}</div>
                <div style="margin-bottom: 6px;"><strong style="color: #94a3b8;">Role:</strong> {alert_data.get('server_role', 'Server')}</div>
                <div style="margin-bottom: 6px;"><strong style="color: #94a3b8;">Target Address:</strong> {alert_data.get('target_address', 'N/A')}</div>
                <div style="margin-bottom: 6px;"><strong style="color: #94a3b8;">Status:</strong> <span style="color: {status_color}; font-weight: bold;">{status_str}</span></div>
                <div style="margin-bottom: 6px;"><strong style="color: #94a3b8;">Reason:</strong> <span style="color: {status_color}; font-weight: bold;">{alert_data.get('reason') or 'Anomalous latency detected'}</span></div>
                <div><strong style="color: #94a3b8;">Timestamp:</strong> {alert_data.get('timestamp', '')}</div>
            """
            title_html = f"Silent Degradation Detected on '{hostname}'"
            text_content = f"PulseWatch Anomaly Warning: Server '{hostname}' is experiencing anomalous latency.\nTarget: {alert_data.get('target_address', 'N/A')}\nReason: {alert_data.get('reason') or 'Anomalous latency detected'}\nTimestamp: {alert_data.get('timestamp', '')}\n"
        elif is_down:
            status_color = "#ef4444"
            badge_text = "CRITICAL ALERT"
            subject_str = f"PulseWatch [{status_str}]: Server {hostname} is {status_str}"
            ai_html = ""
            ai_text = ""
            if ai_summary or ai_suggested_action:
                ai_html = f"""
                <div style="margin-top: 12px; padding-top: 12px; border-top: 1px solid #334155;">
                    <div style="font-size: 11px; text-transform: uppercase; letter-spacing: 1px; color: #94a3b8; margin-bottom: 6px;">AI Triage &middot; NVIDIA NIM</div>
                    {f'<div style="margin-bottom: 4px;"><strong style="color: #94a3b8;">Root Cause:</strong> {ai_summary}</div>' if ai_summary else ''}
                    {f'<div><strong style="color: #94a3b8;">Next Step:</strong> {ai_suggested_action}</div>' if ai_suggested_action else ''}
                </div>
                """
                if ai_summary:
                    ai_text += f"AI Root Cause: {ai_summary}\n"
                if ai_suggested_action:
                    ai_text += f"AI Suggested Action: {ai_suggested_action}\n"
            detail_html = f"""
                <div style="margin-bottom: 6px;"><strong style="color: #94a3b8;">Hostname:</strong> {hostname}</div>
                <div style="margin-bottom: 6px;"><strong style="color: #94a3b8;">Role:</strong> {alert_data.get('server_role', 'Server')}</div>
                <div style="margin-bottom: 6px;"><strong style="color: #94a3b8;">Target Address:</strong> {alert_data.get('target_address', 'N/A')}</div>
                <div style="margin-bottom: 6px;"><strong style="color: #94a3b8;">Status:</strong> <span style="color: {status_color}; font-weight: bold;">{status_str}</span></div>
                <div style="margin-bottom: 6px;"><strong style="color: #94a3b8;">Reason:</strong> <span style="color: {status_color}; font-weight: bold;">{alert_data.get('reason') or 'Health check failed'}</span></div>
                <div><strong style="color: #94a3b8;">Timestamp:</strong> {alert_data.get('timestamp', '')}</div>
                {ai_html}
            """
            title_html = f"Server '{hostname}' is {status_str}"
            text_content = f"PulseWatch Alert: Server '{hostname}' transitioned to {status_str}.\nRole: {alert_data.get('server_role', 'Server')}\nTarget: {alert_data.get('target_address', 'N/A')}\nReason: {alert_data.get('reason') or 'Health check failed'}\n{ai_text}Timestamp: {alert_data.get('timestamp', '')}\n"
        else:
            status_color = "#22c55e"
            badge_text = "RECOVERY NOTIFICATION"
            subject_str = f"PulseWatch [{status_str}]: Server {hostname} is {status_str}"
            detail_html = f"""
                <div style="margin-bottom: 6px;"><strong style="color: #94a3b8;">Hostname:</strong> {hostname}</div>
                <div style="margin-bottom: 6px;"><strong style="color: #94a3b8;">Role:</strong> {alert_data.get('server_role', 'Server')}</div>
                <div style="margin-bottom: 6px;"><strong style="color: #94a3b8;">Target Address:</strong> {alert_data.get('target_address', 'N/A')}</div>
                <div style="margin-bottom: 6px;"><strong style="color: #94a3b8;">Status:</strong> <span style="color: {status_color}; font-weight: bold;">{status_str}</span></div>
                <div><strong style="color: #94a3b8;">Timestamp:</strong> {alert_data.get('timestamp', '')}</div>
            """
            title_html = f"Server '{hostname}' is {status_str}"
            text_content = f"PulseWatch Alert: Server '{hostname}' transitioned to {status_str}.\nRole: {alert_data.get('server_role', 'Server')}\nTarget: {alert_data.get('target_address', 'N/A')}\nTimestamp: {alert_data.get('timestamp', '')}\n"
        
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject_str
        msg["From"] = smtp_email
        msg["To"] = to_email
        
        html_content = f"""
        <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background-color: #0f172a; color: #f8fafc; padding: 28px; border-radius: 12px; max-width: 600px;">
            <div style="font-size: 12px; font-weight: bold; text-transform: uppercase; letter-spacing: 1.5px; color: {status_color}; margin-bottom: 8px;">{badge_text}</div>
            <h2 style="color: #f8fafc; margin-top: 0; margin-bottom: 16px; font-size: 22px;">{title_html}</h2>
            <div style="background-color: #1e293b; padding: 16px; border-radius: 8px; margin-bottom: 20px; font-size: 14px; line-height: 1.6;">
                {detail_html}
            </div>
            <p style="font-size: 12px; color: #64748b; margin: 0;">Automated alert from PulseWatch Monitoring System.</p>
        </div>
        """
        msg.attach(MIMEText(text_content, "plain"))
        msg.attach(MIMEText(html_content, "html"))
        
        try:
            context = ssl.create_default_context()
            server = smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context, timeout=12)
            server.login(smtp_email, smtp_password)
            server.send_message(msg)
            server.quit()
            print(f"[ALERT EMAIL] Successfully sent alert to {to_email} via Port 465 (SSL)", flush=True)
        except Exception:
            server = smtplib.SMTP("smtp.gmail.com", 587, timeout=10)
            server.starttls()
            server.login(smtp_email, smtp_password)
            server.send_message(msg)
            server.quit()
            print(f"[ALERT EMAIL] Successfully sent alert to {to_email} via Port 587 (TLS)", flush=True)
    except Exception as e:
        print(f"[ALERT EMAIL ERROR] Failed to send alert email to {to_email}: {e}", flush=True)

def _truncate_field(value, limit: int) -> str:
    text = "" if value is None else str(value)
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 3)] + "..."


def mask_webhook_url(url: str) -> str:
    """Return a log-safe webhook URL with sensitive path tokens and query values masked."""
    raw = (url or "").strip()
    if not raw:
        return ""
    try:
        parsed = urlsplit(raw)
    except ValueError:
        return "****"
    if not parsed.scheme or not parsed.netloc:
        return "****"

    hostname = (parsed.hostname or "").lower()
    netloc = parsed.netloc
    if parsed.username is not None or parsed.password is not None:
        host_part = f"[{hostname}]" if ":" in hostname else hostname
        if parsed.port is not None:
            host_part = f"{host_part}:{parsed.port}"
        netloc = f"***:***@{host_part}"

    segments = [seg for seg in parsed.path.split("/") if seg]
    masked_segments: list[str] = []

    if hostname in {"discord.com", "discordapp.com"} or hostname.endswith((".discord.com", ".discordapp.com")):
        # Standard Discord webhook: /api/webhooks/<id>/<token>
        if len(segments) >= 4 and segments[0] == "api" and segments[1] == "webhooks":
            webhook_id = segments[2]
            masked_id = f"{webhook_id[:4]}..." if len(webhook_id) > 6 else webhook_id
            token = segments[3]
            masked_token = f"****{token[-4:]}" if len(token) > 4 else "****"
            masked_segments = ["api", "webhooks", masked_id, masked_token]
            if len(segments) > 4:
                masked_segments.extend("****" for _ in segments[4:])
        else:
            masked_segments = [segments[0], *("****" for _ in segments[1:])] if segments else []
    elif hostname == "hooks.slack.com" or hostname.endswith(".slack.com"):
        # Slack webhook: /services/T.../B.../X... -> /services/****
        if segments and segments[0] == "services":
            masked_segments = ["services", "****"] if len(segments) > 1 else ["services"]
        else:
            masked_segments = [segments[0], *("****" for _ in segments[1:])] if segments else []
    elif hostname == "api.telegram.org" or any(seg.startswith("bot") and ":" in seg for seg in segments):
        for seg in segments:
            if seg.startswith("bot") and ":" in seg:
                masked_segments.append("bot****")
            else:
                masked_segments.append(seg)
    else:
        if len(segments) >= 2:
            masked_segments = [segments[0], *("****" for _ in segments[1:])]
        elif len(segments) == 1:
            masked_segments = [segments[0]] if parsed.query else ["****"]

    masked_path = "/" + "/".join(masked_segments) if masked_segments else (parsed.path or "")
    masked_query = ""
    if parsed.query:
        pairs = parse_qsl(parsed.query, keep_blank_values=True)
        if pairs:
            masked_query = "&".join(f"{k}=****" for k, _ in pairs)
        else:
            masked_query = "****"

    return urlunsplit((parsed.scheme, netloc, masked_path, masked_query, ""))


async def post_alert_with_retries(client: httpx.AsyncClient, url: str, payload: dict) -> Optional[httpx.Response]:
    """POST an alert payload, retrying transient delivery failures with backoff."""
    masked_url = mask_webhook_url(url)
    last_error = None
    for attempt in range(1, ALERT_DISPATCH_ATTEMPTS + 1):
        try:
            response = await client.post(url, json=payload, timeout=8.0)
            if 200 <= response.status_code < 300:
                return response
            last_error = f"HTTP {response.status_code}"
        except httpx.HTTPError as exc:
            err_text = str(exc) or exc.__class__.__name__
            last_error = err_text.replace(url, masked_url) if url else err_text
        print(
            f"[DISPATCH RETRY] {masked_url} not delivered ({last_error}); attempt {attempt}/{ALERT_DISPATCH_ATTEMPTS}.",
            flush=True,
        )
        if attempt < ALERT_DISPATCH_ATTEMPTS:
            await asyncio.sleep(ALERT_DISPATCH_BACKOFF_SECONDS * (2 ** (attempt - 1)))
    print(f"[DISPATCH FAILED] Giving up on {masked_url} after {ALERT_DISPATCH_ATTEMPTS} attempt(s): {last_error}", flush=True)
    return None

async def dispatch_single_notification(client: httpx.AsyncClient, channel: dict, alert_data: dict):
    channel_type = (channel.get("channel_type") or "").strip().lower()
    destination = (channel.get("destination_url") or "").strip()
    
    if not destination:
        return

    hostname = alert_data.get("hostname", "Unknown")
    status_str = alert_data.get("status", "UNKNOWN")
    alert_type = alert_data.get("alert_type", "STATE_TRANSITION")
    is_ssl = alert_type == "SSL_EXPIRATION_WARNING"
    is_anomaly = alert_type == "ANOMALY_DEGRADATION"
    is_down = status_str == "DOWN"
    # Failure detail captured by the probe, e.g. "Connection refused" or "Expected HTTP 200, got 503".
    reason = alert_data.get("reason") or alert_data.get("error")
    ai_summary = alert_data.get("ai_summary")
    ai_suggested_action = alert_data.get("ai_suggested_action")
    emoji = "⚠️" if (is_ssl or is_anomaly) else ("🔴" if is_down else "🟢")

    masked_destination = destination if channel_type == "email" else mask_webhook_url(destination)

    try:
        if channel_type == "email":
            await asyncio.to_thread(send_alert_email, destination, alert_data)
        elif channel_type == "discord":
            embed_color = 16107020 if (is_ssl or is_anomaly) else (15158332 if is_down else 3066993)
            fields = [
                {"name": "Hostname", "value": hostname, "inline": True},
                {"name": "Status", "value": status_str, "inline": True},
                {"name": "Target", "value": alert_data.get("target_address", "N/A"), "inline": False}
            ]
            if is_ssl:
                fields.append({"name": "SSL Expiry", "value": alert_data.get("ssl_expiry_date", "N/A"), "inline": True})
                fields.append({"name": "Days Left", "value": str(alert_data.get("ssl_days_remaining", "N/A")), "inline": True})
            if reason:
                fields.append({"name": "Reason", "value": _truncate_field(reason, DISCORD_FIELD_CHAR_LIMIT), "inline": False})
            if ai_summary:
                fields.append({"name": "AI Root Cause", "value": _truncate_field(ai_summary, DISCORD_FIELD_CHAR_LIMIT), "inline": False})
            if ai_suggested_action:
                fields.append({"name": "AI Suggested Action", "value": _truncate_field(ai_suggested_action, DISCORD_FIELD_CHAR_LIMIT), "inline": False})
            fields.append({"name": "Timestamp", "value": alert_data.get("timestamp", ""), "inline": False})
            
            embed_title = (
                f"SSL Warning: {alert_data.get('ssl_days_remaining')} Days Left"
                if is_ssl
                else ("Degraded Performance: Anomaly Detected" if is_anomaly else f"Server Status: {status_str}")
            )
            payload = {
                "content": f"{emoji} **[PulseWatch Alert]** Server `{hostname}`: **{status_str}**!",
                "embeds": [
                    {
                        "title": embed_title,
                        "color": embed_color,
                        "fields": fields,
                        "footer": {"text": "PulseWatch Alerting Engine"}
                    }
                ]
            }
            res = await post_alert_with_retries(client, destination, payload)
            if res is not None:
                print(f"[DISPATCH DISCORD] Status {res.status_code} for {masked_destination}", flush=True)
        elif channel_type == "slack":
            if is_ssl:
                msg_txt = f"⚠️ *[PulseWatch SSL Warning]* SSL Certificate for *{hostname}* ({alert_data.get('target_address')}) will expire in *{alert_data.get('ssl_days_remaining')} day(s)* on {alert_data.get('ssl_expiry_date')}."
            elif is_anomaly:
                msg_txt = f"⚠️ *[PulseWatch Anomaly Warning]* Server *{hostname}* is experiencing silent latency degradation!\n*Target:* {alert_data.get('target_address')}\n*Time:* {alert_data.get('timestamp')}"
            else:
                msg_txt = f"{emoji} *[PulseWatch Alert]* Server *{hostname}* is now *{status_str}*!\n*Target:* {alert_data.get('target_address')}\n*Time:* {alert_data.get('timestamp')}"
            if reason:
                msg_txt = f"{msg_txt}\n*Reason:* {reason}"
            if ai_summary:
                msg_txt = f"{msg_txt}\n*AI Root Cause:* {ai_summary}"
            if ai_suggested_action:
                msg_txt = f"{msg_txt}\n*AI Suggested Action:* {ai_suggested_action}"
            blocks = [{"type": "section", "text": {"type": "mrkdwn", "text": msg_txt}}]
            payload = {"text": msg_txt, "blocks": blocks}
            res = await post_alert_with_retries(client, destination, payload)
            if res is not None:
                print(f"[DISPATCH SLACK] Status {res.status_code} for {masked_destination}", flush=True)
        elif channel_type == "telegram":
            event_name = (
                "ssl.expiration_warning"
                if is_ssl
                else ("server.anomaly_detected" if is_anomaly else "server.status_change")
            )
            payload = {
                "event": event_name,
                "hostname": hostname,
                "status": status_str,
                "target_address": alert_data.get("target_address"),
                "ssl_expiry_date": alert_data.get("ssl_expiry_date"),
                "reason": reason,
                "ssl_days_remaining": alert_data.get("ssl_days_remaining"),
                "timestamp": alert_data.get("timestamp")
            }
            if ai_summary:
                payload["ai_summary"] = ai_summary
            if ai_suggested_action:
                payload["ai_suggested_action"] = ai_suggested_action
            res = await post_alert_with_retries(client, destination, payload)
            if res is not None:
                print(f"[DISPATCH TELEGRAM] Status {res.status_code} for {masked_destination}", flush=True)
        else:
            event_name = (
                "ssl.expiration_warning"
                if is_ssl
                else ("server.anomaly_detected" if is_anomaly else "server.status_change")
            )
            payload = {
                "event": event_name,
                "server_id": alert_data.get("server_id"),
                "hostname": hostname,
                "server_role": alert_data.get("server_role"),
                "target_address": alert_data.get("target_address"),
                "status": status_str,
                "previous_status": alert_data.get("previous_status"),
                "reason": reason,
                "ssl_expiry_date": alert_data.get("ssl_expiry_date"),
                "ssl_days_remaining": alert_data.get("ssl_days_remaining"),
                "timestamp": alert_data.get("timestamp"),
                "message": alert_data.get("message", f"Server '{hostname}' alert")
            }
            if ai_summary:
                payload["ai_summary"] = ai_summary
            if ai_suggested_action:
                payload["ai_suggested_action"] = ai_suggested_action
            if is_anomaly:
                payload["anomaly_score"] = alert_data.get("anomaly_score")
                payload["latency_ms"] = alert_data.get("latency_ms")
            res = await post_alert_with_retries(client, destination, payload)
            if res is not None:
                print(f"[DISPATCH WEBHOOK] Status {res.status_code} for {masked_destination}", flush=True)
    except Exception as e:
        err_msg = str(e).replace(destination, masked_destination) if destination else str(e)
        print(f"[DISPATCH ERROR] Failed to send alert to {channel_type} ({masked_destination}): {err_msg}", flush=True)

async def dispatch_state_transition_alerts(transitions: list[dict]):
    if not transitions:
        return
        
    db = SessionLocal()
    try:
        user_ids = {t["user_id"] for t in transitions if t.get("user_id") is not None}
        if not user_ids:
            channels = db.query(NotificationChannel).filter(NotificationChannel.is_active == 1).all()
        else:
            channels = db.query(NotificationChannel).filter(
                NotificationChannel.user_id.in_(user_ids),
                NotificationChannel.is_active == 1
            ).all()
        
        user_channels: dict[int, list[dict]] = {}
        for ch in channels:
            user_channels.setdefault(ch.user_id, []).append({
                "id": ch.id,
                "server_id": ch.server_id,
                "channel_type": ch.channel_type,
                "destination_url": ch.destination_url
            })
    finally:
        db.close()

    async with httpx.AsyncClient(verify=ALERT_HTTP_VERIFY) as client:
        tasks = []
        for t in transitions:
            u_id = t.get("user_id")
            monitor_id = t.get("server_id")
            if u_id is None:
                candidate_channels = [ch for owned in user_channels.values() for ch in owned]
            else:
                candidate_channels = user_channels.get(u_id, [])
            # A channel receives this alert when it is pinned to this exact monitor,
            # or when it is account-wide (server_id IS NULL) as a global fallback.
            dest_channels = [
                ch for ch in candidate_channels
                if ch["server_id"] is None or ch["server_id"] == monitor_id
            ]
            print(f"[ALERT DISPATCH] Preparing to dispatch {t['status']} alert for server '{t['hostname']}' to {len(dest_channels)} matching notification channel(s)...", flush=True)
            for ch in dest_channels:
                tasks.append(dispatch_single_notification(client, ch, t))
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
            print(f"[ALERT DISPATCH] Completed dispatching {len(tasks)} notification task(s).", flush=True)

def hash_password(password: str) -> str:
    pwd_bytes = password.encode("utf-8")[:72]
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(pwd_bytes, salt).decode("utf-8")

def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        pwd_bytes = plain_password.encode("utf-8")[:72]
        return bcrypt.checkpw(pwd_bytes, hashed_password.encode("utf-8"))
    except Exception:
        return False

def consume_otp(db: Session, user_id: int, code: str, action: str) -> bool:
    now_iso = datetime.now(timezone.utc).isoformat()
    deleted_otp_id = db.execute(
        delete(OTPCode).where(
            OTPCode.user_id == user_id,
            OTPCode.code == code,
            OTPCode.action == action,
            OTPCode.expires_at > now_iso,
        ).returning(OTPCode.id)
    ).scalars().first()
    return deleted_otp_id is not None

def create_access_token(user_id: int, username: str, session_version: int) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    payload = {
        "user_id": user_id,
        "sub": username,
        "session_version": session_version,
        "exp": expire
    }
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=ALGORITHM)

def get_current_user(request: Request, db: Session = Depends(get_db)) -> int:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    try:
        user_id, token_session_version = decode_access_token(token)
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session")
    user = db.query(User).filter(User.id == user_id).first()
    if not user or user.session_version != token_session_version:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session is no longer valid")
    return user_id


@app.post("/register")
def register(request: Request, response: Response, auth: UserAuth, db: Session = Depends(get_db)):
    enforce_rate_limit(request, "register")
    clean_username = auth.username.strip()
    if not clean_username or not auth.password:
        raise HTTPException(status_code=400, detail="Username and password cannot be empty")
    
    existing_user = db.query(User).filter(User.username == clean_username).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Username already exists")
    
    try:
        validate_password_policy(auth.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    hashed = hash_password(auth.password)
    new_user = User(
        username=clean_username,
        password_hash=hashed,
        email=f"{clean_username}@pulsewatch.local",
        is_2fa_enabled=0
    )
    
    try:
        db.add(new_user)
        db.commit()
        db.refresh(new_user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Username already exists")
    except Exception as exc:
        db.rollback()
        raise masked_internal_error("Unable to create account", exc) from exc
        
    set_session_cookie(response, new_user)
    return {
        "user_id": new_user.id,
        "username": new_user.username
    }

@app.post("/login")
def login(request: Request, response: Response, background_tasks: BackgroundTasks, auth: UserAuth, db: Session = Depends(get_db)):
    enforce_rate_limit(request, "login", record_attempt=False)
    clean_username = auth.username.strip()
    user = db.query(User).filter(User.username == clean_username).first()
    
    if not user or not verify_password(auth.password, user.password_hash):
        record_auth_failure(request, "login")
        raise HTTPException(status_code=401, detail="Invalid username or password")

    clear_auth_failures(request, "login")
        
    if user.is_2fa_enabled:
        target_email = user.email.strip() if user.email and user.email.strip() else f"{clean_username}@pulsewatch.local"
        code = generate_otp_code()
        expires_at = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
        
        db.query(OTPCode).filter(OTPCode.user_id == user.id, OTPCode.action == "login").delete()
        otp = OTPCode(user_id=user.id, code=code, action="login", expires_at=expires_at)
        db.add(otp)
        db.commit()
        
        if background_tasks:
            background_tasks.add_task(send_actual_otp_email, target_email, code)
        else:
            send_actual_otp_email(target_email, code)
            
        return {
            "require_2fa": True,
            "username": clean_username,
            "email": target_email,
            "message": f"Two-factor authentication code sent to {target_email}"
        }
        
    set_session_cookie(response, user)
    return {
        "user_id": user.id,
        "username": clean_username,
        "require_2fa": False
    }

@app.post("/verify-otp")
@app.post("/login/verify")
def login_verify(request: Request, response: Response, data: LoginVerify, db: Session = Depends(get_db)):
    enforce_rate_limit(request, "verify-otp", record_attempt=False)
    clean_username = data.username.strip()
    clean_otp = data.otp_code.strip()
    
    if not clean_username or not clean_otp:
        raise HTTPException(status_code=400, detail="Username and verification code are required")
        
    user = db.query(User).filter(User.username == clean_username).first()
    if not user:
        record_auth_failure(request, "verify-otp")
        raise HTTPException(status_code=400, detail="Invalid or expired 2FA code")
        
    otp = consume_otp(db, user.id, clean_otp, "login")
    
    if not otp:
        record_auth_failure(request, "verify-otp")
        raise HTTPException(status_code=400, detail="Invalid or expired 2FA code")
        
    db.commit()
    clear_auth_failures(request, "verify-otp")
    
    set_session_cookie(response, user)
    return {
        "user_id": user.id,
        "username": clean_username
    }

@app.post("/logout")
def logout(response: Response):
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/", secure=True, httponly=True, samesite="none")
    return {"message": "Signed out successfully"}

@app.get("/users/me")
def get_user_profile(current_user_id: int = Depends(get_current_user), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == current_user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email or "",
        "is_2fa_enabled": bool(user.is_2fa_enabled)
    }

@app.put("/users/email")
def update_email(request: Request, response: Response, data: UpdateEmail, current_user_id: int = Depends(get_current_user), db: Session = Depends(get_db)):
    enforce_rate_limit(request, "settings-otp", record_attempt=False)
    clean_email = data.email.strip()
    clean_otp = (data.otp_code or "").strip()
    if not clean_email or not data.current_password or not clean_otp:
        raise HTTPException(status_code=400, detail="Email, current password, and verification code are required")
    user = db.query(User).filter(User.id == current_user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not verify_password(data.current_password, user.password_hash):
        record_auth_failure(request, "settings-otp")
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    if not consume_otp(db, current_user_id, clean_otp, "update_settings"):
        record_auth_failure(request, "settings-otp")
        raise HTTPException(status_code=400, detail="Invalid or expired verification code")
    user.email = clean_email
    user.session_version += 1
    db.commit()
    db.refresh(user)
    clear_auth_failures(request, "settings-otp")
    set_session_cookie(response, user)
    return {"message": "Email updated successfully", "email": clean_email}

@app.put("/users/2fa-toggle")
def toggle_2fa(request: Request, response: Response, data: Optional[Toggle2FA] = None, current_user_id: int = Depends(get_current_user), db: Session = Depends(get_db)):
    enforce_rate_limit(request, "settings-otp", record_attempt=False)
    if data is None or not data.current_password or not (data.otp_code or "").strip():
        raise HTTPException(status_code=400, detail="Current password and verification code are required")
    user = db.query(User).filter(User.id == current_user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not verify_password(data.current_password, user.password_hash):
        record_auth_failure(request, "settings-otp")
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    if not consume_otp(db, current_user_id, data.otp_code.strip(), "update_settings"):
        record_auth_failure(request, "settings-otp")
        raise HTTPException(status_code=400, detail="Invalid or expired verification code")
    if data.is_2fa_enabled is not None:
        new_val = 1 if data.is_2fa_enabled else 0
    else:
        new_val = 0 if user.is_2fa_enabled else 1
    user.is_2fa_enabled = new_val
    user.session_version += 1
    db.commit()
    db.refresh(user)
    clear_auth_failures(request, "settings-otp")
    set_session_cookie(response, user)
    return {
        "message": f"Two-Factor Authentication {'enabled' if new_val else 'disabled'} successfully",
        "is_2fa_enabled": bool(new_val)
    }

@app.post("/resend-otp")
@app.post("/users/request-otp")
def request_otp(request: Request, background_tasks: BackgroundTasks, data: Optional[RequestOTP] = None, current_user_id: int = Depends(get_current_user), db: Session = Depends(get_db)):
    enforce_rate_limit(request, "resend-otp")
    action = (data.action if data and data.action else "update_settings").strip()
    user = db.query(User).filter(User.id == current_user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
        
    target_email = user.email.strip() if user.email and user.email.strip() else f"{user.username}@pulsewatch.local"
    code = generate_otp_code()
    expires_at = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
    
    db.query(OTPCode).filter(OTPCode.user_id == current_user_id, OTPCode.action == action).delete()
    otp = OTPCode(user_id=current_user_id, code=code, action=action, expires_at=expires_at)
    db.add(otp)
    db.commit()
    
    if background_tasks:
        background_tasks.add_task(send_actual_otp_email, target_email, code)
    else:
        send_actual_otp_email(target_email, code)
        
    return {
        "message": f"Verification code sent to {target_email}",
        "email": target_email,
        "expires_in_minutes": 10
    }

@app.put("/users/username")
def update_username(request: Request, response: Response, data: UpdateUsername, current_user_id: int = Depends(get_current_user), db: Session = Depends(get_db)):
    enforce_rate_limit(request, "settings-otp", record_attempt=False)
    clean_username = data.username.strip()
    clean_otp = (data.otp_code or "").strip()
    if not clean_username:
        raise HTTPException(status_code=400, detail="Username cannot be empty")
    if not clean_otp:
        raise HTTPException(status_code=400, detail="Verification code is required")
        
    otp = consume_otp(db, current_user_id, clean_otp, "update_settings")
    if not otp:
        record_auth_failure(request, "settings-otp")
        raise HTTPException(status_code=400, detail="Invalid or expired verification code")
        
    existing = db.query(User).filter(User.username == clean_username, User.id != current_user_id).first()
    if existing:
        raise HTTPException(status_code=400, detail="Username already taken")
        
    user = db.query(User).filter(User.id == current_user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
        
    user.username = clean_username
    user.session_version += 1
    db.commit()
    db.refresh(user)
    clear_auth_failures(request, "settings-otp")
    set_session_cookie(response, user)
    return {
        "message": "Username updated successfully",
        "username": clean_username
    }

@app.put("/users/password")
def update_password(request: Request, response: Response, data: UpdatePassword, current_user_id: int = Depends(get_current_user), db: Session = Depends(get_db)):
    enforce_rate_limit(request, "settings-otp", record_attempt=False)
    clean_otp = (data.otp_code or "").strip()
    if not data.current_password or not data.new_password:
        raise HTTPException(status_code=400, detail="Current and new password are required")
    if not clean_otp:
        raise HTTPException(status_code=400, detail="Verification code is required")
    try:
        validate_password_policy(data.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
        
    otp = consume_otp(db, current_user_id, clean_otp, "update_settings")
    if not otp:
        record_auth_failure(request, "settings-otp")
        raise HTTPException(status_code=400, detail="Invalid or expired verification code")
        
    user = db.query(User).filter(User.id == current_user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
        
    if not verify_password(data.current_password, user.password_hash):
        record_auth_failure(request, "settings-otp")
        raise HTTPException(status_code=400, detail="Incorrect current password")
        
    user.password_hash = hash_password(data.new_password)
    user.session_version += 1
    db.commit()
    db.refresh(user)
    clear_auth_failures(request, "settings-otp")
    set_session_cookie(response, user)
    return {"message": "Password updated successfully"}

@app.get("/install.sh")
def get_install_script():
    return FileResponse("install.sh", media_type="text/x-shellscript")

@app.get("/agent/metric_agent.py")
def get_metric_agent():
    return FileResponse("metric_agent.py", media_type="text/x-python")

def serialize_server_summary(db: Session, s: Server) -> dict:
    latest = (
        db.query(HealthCheck)
        .filter(HealthCheck.server_id == s.server_id)
        .order_by(HealthCheck.timestamp.desc(), HealthCheck.id.desc())
        .first()
    )
    telemetry = json.loads(latest.telemetry_json) if latest and latest.telemetry_json else {}
    cutoff_24h = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    recent_anomaly_count = (
        db.query(HealthCheck)
        .filter(
            HealthCheck.server_id == s.server_id,
            HealthCheck.timestamp >= cutoff_24h,
            HealthCheck.is_anomaly == True,  # noqa: E712
        )
        .count()
    )
    latest_is_anomaly = bool(latest and getattr(latest, "is_anomaly", False))
    current_anomaly = bool(s.is_active and latest_is_anomaly)
    active_incident_payload = None
    if not s.is_active:
        open_incident = (
            db.query(Incident)
            .filter(Incident.server_id == s.server_id, Incident.status == "DOWN")
            .order_by(Incident.started_at.desc(), Incident.id.desc())
            .first()
        )
        if open_incident:
            active_incident_payload = {
                "id": open_incident.id,
                "reason": open_incident.reason,
                "status_code": open_incident.status_code,
                "started_at": open_incident.started_at,
                "ai_summary": open_incident.ai_summary,
                "ai_suggested_action": open_incident.ai_suggested_action,
            }

    channel_ids = [
        row[0]
        for row in db.query(NotificationChannel.id)
        .filter(NotificationChannel.server_id == s.server_id, NotificationChannel.user_id == s.user_id)
        .order_by(NotificationChannel.id.asc())
        .all()
    ]

    return {
        "server_id": s.server_id,
        "user_id": s.user_id,
        "hostname": s.hostname,
        "server_role": s.server_role,
        "target_address": s.target_address,
        "active_connections": s.active_connections,
        "is_active": s.is_active,
        "ssl_expiry_date": s.ssl_expiry_date,
        "ssl_days_remaining": s.ssl_days_remaining,
        "monitor_type": s.monitor_type or "http",
        "port": s.port,
        "expected_status_code": s.expected_status_code or 200,
        "heartbeat_interval_seconds": s.heartbeat_interval_seconds,
        "dns_record_type": s.dns_record_type or "A",
        "last_heartbeat_at": s.last_heartbeat_at,
        "telemetry": telemetry,
        "last_checked_at": latest.timestamp if latest else None,
        "anomaly_alerts_enabled": bool(s.anomaly_alerts_enabled if s.anomaly_alerts_enabled is not None else True),
        "current_anomaly": current_anomaly,
        "recent_anomaly_count": recent_anomaly_count,
        "anomaly_score": getattr(latest, "anomaly_score", None) if latest_is_anomaly else None,
        "active_incident": active_incident_payload,
        "notification_channel_ids": channel_ids,
    }


def _validate_monitor_target(monitor_type: str, raw_target: str) -> str:
    if monitor_type in {"http", "head"}:
        try:
            validated_target = validate_and_resolve_target(raw_target)
            return validated_target.original_url
        except UnsafeTargetError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    target_address = (raw_target or "").strip()
    if not target_address or any(char in target_address for char in "\r\n/\\"):
        raise HTTPException(status_code=400, detail="Invalid monitor target")
    return target_address


def _validate_monitor_params(
    monitor_type: str,
    port: Optional[int],
    expected_status_code: Optional[int],
    heartbeat_interval_seconds: Optional[int],
) -> None:
    if monitor_type in {"tcp", "ssh", "smtp"}:
        if port is None or port < 1 or port > 65535:
            raise HTTPException(status_code=400, detail="TCP port must be between 1 and 65535")
    if monitor_type in {"http", "head"} and expected_status_code is not None:
        if expected_status_code < 100 or expected_status_code > 599:
            raise HTTPException(status_code=400, detail="Expected status code must be between 100 and 599")
    if monitor_type == "push":
        if heartbeat_interval_seconds is None or heartbeat_interval_seconds < 5:
            raise HTTPException(status_code=400, detail="Heartbeat interval must be at least 5 seconds")


@app.get("/servers")
def get_servers(current_user_id: int = Depends(get_current_user), db: Session = Depends(get_db)):
    servers = db.query(Server).filter(Server.user_id == current_user_id).all()
    return [serialize_server_summary(db, s) for s in servers]

@app.post("/servers")
def add_server(server: ServerCreate, current_user_id: int = Depends(get_current_user), db: Session = Depends(get_db)):
    monitor_type = server.type.lower()
    clean_hostname = server.hostname.strip()
    if not clean_hostname:
        raise HTTPException(status_code=400, detail="Monitor name is required")
    _validate_monitor_params(monitor_type, server.port, server.expected_status_code, server.heartbeat_interval_seconds)
    target_address = _validate_monitor_target(monitor_type, server.target_address)

    new_server = Server(
        user_id=current_user_id,
        hostname=clean_hostname,
        server_role=server.server_role.strip(),
        target_address=target_address,
        monitor_type=monitor_type,
        port=server.port,
        push_token=server.push_token or (secrets.token_urlsafe(32) if monitor_type == "push" else None),
        expected_status_code=server.expected_status_code,
        heartbeat_interval_seconds=server.heartbeat_interval_seconds,
        dns_record_type=server.record_type,
        anomaly_alerts_enabled=bool(server.anomaly_alerts_enabled),
        active_connections=0,
        is_active=1
    )
    db.add(new_server)
    db.commit()
    db.refresh(new_server)
    return {
        "server_id": new_server.server_id,
        "user_id": new_server.user_id,
        "hostname": new_server.hostname,
        "server_role": new_server.server_role,
        "target_address": new_server.target_address,
        "type": new_server.monitor_type,
        "port": new_server.port,
        "push_token": new_server.push_token,
        "expected_status_code": new_server.expected_status_code,
        "heartbeat_interval_seconds": new_server.heartbeat_interval_seconds,
        "anomaly_alerts_enabled": bool(new_server.anomaly_alerts_enabled),
        "active_connections": new_server.active_connections,
        "is_active": new_server.is_active,
        "ssl_expiry_date": new_server.ssl_expiry_date,
        "ssl_days_remaining": new_server.ssl_days_remaining,
        "message": "Server added"
    }

@app.put("/servers/{server_id}")
@app.patch("/servers/{server_id}")
def update_server(server_id: int, server: ServerUpdate, current_user_id: int = Depends(get_current_user), db: Session = Depends(get_db)):
    server_obj = db.query(Server).filter(Server.server_id == server_id, Server.user_id == current_user_id).first()
    if not server_obj:
        raise HTTPException(status_code=404, detail="Server not found")

    provided = _provided_fields(server)
    previous_target = server_obj.target_address
    previous_type = (server_obj.monitor_type or "http").lower()
    previous_port = server_obj.port

    next_type = (server.type or previous_type).lower()
    next_target_raw = server.target_address if "target_address" in provided and server.target_address is not None else server_obj.target_address
    next_port = server.port if "port" in provided else server_obj.port
    next_expected_code = server.expected_status_code if "expected_status_code" in provided else server_obj.expected_status_code
    next_heartbeat = server.heartbeat_interval_seconds if "heartbeat_interval_seconds" in provided else server_obj.heartbeat_interval_seconds

    if "hostname" in provided:
        clean_hostname = (server.hostname or "").strip()
        if not clean_hostname:
            raise HTTPException(status_code=400, detail="Monitor name is required")
        server_obj.hostname = clean_hostname

    if "server_role" in provided and server.server_role is not None:
        server_obj.server_role = server.server_role.strip() or f"{next_type.upper()} monitor"

    if any(field in provided for field in ("type", "target_address", "port", "expected_status_code", "heartbeat_interval_seconds")):
        _validate_monitor_params(next_type, next_port, next_expected_code, next_heartbeat)

    if any(field in provided for field in ("type", "target_address")):
        validated_target = _validate_monitor_target("push" if next_type == "push" else next_type, "push" if next_type == "push" else next_target_raw)
        server_obj.target_address = validated_target

    if "type" in provided and server.type is not None:
        server_obj.monitor_type = next_type
        if next_type == "push" and not server_obj.push_token:
            server_obj.push_token = secrets.token_urlsafe(32)

    if "port" in provided:
        server_obj.port = next_port

    if "expected_status_code" in provided and server.expected_status_code is not None:
        server_obj.expected_status_code = server.expected_status_code

    if "heartbeat_interval_seconds" in provided:
        server_obj.heartbeat_interval_seconds = next_heartbeat

    if "record_type" in provided and server.record_type is not None:
        server_obj.dns_record_type = server.record_type.strip().upper() or "A"

    if server.anomaly_alerts_enabled is not None:
        server_obj.anomaly_alerts_enabled = bool(server.anomaly_alerts_enabled)

    if "notification_channel_ids" in provided and server.notification_channel_ids is not None:
        requested_ids = {int(cid) for cid in server.notification_channel_ids}
        if requested_ids:
            owned_channels = (
                db.query(NotificationChannel)
                .filter(
                    NotificationChannel.user_id == current_user_id,
                    NotificationChannel.id.in_(requested_ids),
                )
                .all()
            )
            if len(owned_channels) != len(requested_ids):
                raise HTTPException(status_code=404, detail="One or more notification channels were not found for this account")
            for ch in owned_channels:
                ch.server_id = server_id
        currently_pinned = (
            db.query(NotificationChannel)
            .filter(
                NotificationChannel.user_id == current_user_id,
                NotificationChannel.server_id == server_id,
            )
            .all()
        )
        for ch in currently_pinned:
            if ch.id not in requested_ids:
                ch.server_id = None

    if server.is_active is not None:
        server_obj.is_active = server.is_active
        timestamp = datetime.now(timezone.utc).isoformat()
        hc = HealthCheck(server_id=server_id, status=server.is_active, timestamp=timestamp, cpu_usage=None, ram_usage=None)
        mr = MetricRaw(server_id=server_id, status=server.is_active, timestamp=timestamp, cpu_usage=None, ram_usage=None)
        db.add(hc)
        db.add(mr)

    db.commit()
    db.refresh(server_obj)

    target_changed = (
        server_obj.target_address != previous_target
        or (server_obj.monitor_type or "http").lower() != previous_type
        or server_obj.port != previous_port
    )
    if target_changed:
        anomaly_detector.invalidate(server_id)
        consecutive_anomalies.pop(server_id, None)
        last_anomaly_alert_at.pop(server_id, None)

    summary = serialize_server_summary(db, server_obj)
    return {**summary, "message": "Server updated"}

@app.api_route("/api/monitors/push/{push_token}", methods=["GET", "POST"])
def push_monitor_heartbeat(push_token: str, db: Session = Depends(get_db)):
    monitor = db.query(Server).filter(Server.push_token == push_token, Server.monitor_type == "push").first()
    if not monitor:
        raise HTTPException(status_code=404, detail="Monitor not found")
    timestamp = datetime.now(timezone.utc).isoformat()
    monitor.last_heartbeat_at = timestamp
    monitor.is_active = 1
    db.add(HealthCheck(server_id=monitor.server_id, status=1, timestamp=timestamp))
    db.add(MetricRaw(server_id=monitor.server_id, status=1, timestamp=timestamp))
    db.commit()
    return {"status": "Online", "monitor_id": monitor.server_id, "timestamp": timestamp}

@app.delete("/servers/{server_id}")
def delete_server(server_id: int, current_user_id: int = Depends(get_current_user), db: Session = Depends(get_db)):
    server_obj = db.query(Server).filter(Server.server_id == server_id, Server.user_id == current_user_id).first()
    if not server_obj:
        raise HTTPException(status_code=404, detail="Server not found")
        
    db.query(HealthCheck).filter(HealthCheck.server_id == server_id).delete()
    db.query(MetricRaw).filter(MetricRaw.server_id == server_id).delete()
    db.query(MetricHourly).filter(MetricHourly.server_id == server_id).delete()
    db.query(Incident).filter(Incident.server_id == server_id).delete(synchronize_session=False)
    # Channels pinned to this monitor go with it; account-wide channels
    # (server_id IS NULL) are untouched. ON DELETE CASCADE covers this as well,
    # but deleting explicitly keeps the behaviour identical on databases where
    # foreign keys are not enforced.
    removed_channels = db.query(NotificationChannel).filter(
        NotificationChannel.server_id == server_id
    ).delete(synchronize_session=False)
    db.delete(server_obj)
    db.commit()
    anomaly_detector.invalidate(server_id)
    consecutive_failures.pop(server_id, None)
    consecutive_anomalies.pop(server_id, None)
    last_anomaly_alert_at.pop(server_id, None)
    return {"message": "Server deleted", "notification_channels_removed": removed_channels or 0}

@app.get("/servers/{server_id}/history")
def get_server_history(server_id: int, hours: int = 1, time_range: Optional[str] = None, current_user_id: int = Depends(get_current_user), db: Session = Depends(get_db)):
    server_obj = db.query(Server).filter(Server.server_id == server_id, Server.user_id == current_user_id).first()
    if not server_obj:
        raise HTTPException(status_code=404, detail="Server not found")
        
    if time_range:
        range_days = {"24h": 1, "7d": 7, "30d": 30}
        if time_range not in range_days:
            raise HTTPException(status_code=400, detail="time_range must be one of 24h, 7d, or 30d")
        hours = range_days[time_range] * 24
    else:
        time_range = "24h" if hours <= 24 else ("7d" if hours <= 168 else "30d")
    cutoff_time = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
    checks = db.query(HealthCheck).filter(
        HealthCheck.server_id == server_id,
        HealthCheck.timestamp >= cutoff_time
    ).order_by(HealthCheck.timestamp.desc()).all()
    
    result = [
        {
            "status": c.status,
            "timestamp": c.timestamp,
            "cpu_usage": c.cpu_usage,
            "ram_usage": c.ram_usage,
            "is_anomaly": bool(getattr(c, "is_anomaly", False)),
            "anomaly_score": getattr(c, "anomaly_score", None),
            "telemetry": json.loads(c.telemetry_json) if c.telemetry_json else {}
        }
        for c in checks
    ]
    if time_range == "24h" and len(result) > 500:
        result = result[::max(1, len(result) // 500)]
    elif time_range in {"7d", "30d"}:
        buckets = {}
        for point in result:
            dt = datetime.fromisoformat(point["timestamp"])
            key = dt.date().isoformat()
            bucket = buckets.setdefault(
                key,
                {
                    "values": [],
                    "statuses": [],
                    "anomalies": [],
                    "scores": [],
                    "timestamp": dt.replace(hour=0, minute=0, second=0, microsecond=0).isoformat(),
                },
            )
            bucket["statuses"].append(point["status"])
            bucket["anomalies"].append(bool(point.get("is_anomaly", False)))
            if point.get("anomaly_score") is not None:
                bucket["scores"].append(point["anomaly_score"])
            latency = next((point["telemetry"].get(k) for k in ("response_time_ms", "handshake_time_ms", "latency_ms") if point["telemetry"].get(k) is not None), None)
            if latency is not None: bucket["values"].append(latency)
        result = [
            {
                "status": 1 if sum(b["statuses"]) >= len(b["statuses"]) / 2 else 0,
                "timestamp": b["timestamp"],
                "cpu_usage": None,
                "ram_usage": None,
                "is_anomaly": any(b["anomalies"]),
                "anomaly_score": min(b["scores"]) if b["scores"] else None,
                "telemetry": {
                    "response_time_ms": round(sum(b["values"]) / len(b["values"]), 2) if b["values"] else None,
                    "is_success": bool(b["statuses"] and sum(b["statuses"]) >= len(b["statuses"]) / 2),
                },
            }
            for b in buckets.values()
        ]
    return result


def _serialize_incident(inc: Incident) -> dict:
    return {
        "id": inc.id,
        "server_id": inc.server_id,
        "user_id": inc.user_id,
        "hostname": inc.hostname,
        "target_address": inc.target_address,
        "status": inc.status,
        "status_code": inc.status_code,
        "reason": inc.reason,
        "started_at": inc.started_at,
        "resolved_at": inc.resolved_at,
        "ai_summary": inc.ai_summary,
        "ai_suggested_action": inc.ai_suggested_action,
    }


@app.get("/incidents")
def get_incidents(server_id: Optional[int] = None, limit: int = 50, current_user_id: int = Depends(get_current_user), db: Session = Depends(get_db)):
    query = db.query(Incident).filter(Incident.user_id == current_user_id)
    if server_id is not None:
        query = query.filter(Incident.server_id == server_id)
    incidents = query.order_by(Incident.started_at.desc(), Incident.id.desc()).limit(min(max(1, limit), 200)).all()
    return [_serialize_incident(inc) for inc in incidents]


@app.get("/servers/{server_id}/incidents")
def get_server_incidents(server_id: int, limit: int = 25, current_user_id: int = Depends(get_current_user), db: Session = Depends(get_db)):
    server_obj = db.query(Server).filter(Server.server_id == server_id, Server.user_id == current_user_id).first()
    if not server_obj:
        raise HTTPException(status_code=404, detail="Server not found")
    incidents = (
        db.query(Incident)
        .filter(Incident.server_id == server_id, Incident.user_id == current_user_id)
        .order_by(Incident.started_at.desc(), Incident.id.desc())
        .limit(min(max(1, limit), 100))
        .all()
    )
    return [_serialize_incident(inc) for inc in incidents]

@app.get("/servers/{server_id}/logs")
def get_server_logs(server_id: int, status: int, limit: int = 50, current_user_id: int = Depends(get_current_user), db: Session = Depends(get_db)):
    server_obj = db.query(Server).filter(Server.server_id == server_id, Server.user_id == current_user_id).first()
    if not server_obj:
        raise HTTPException(status_code=404, detail="Server not found")
        
    checks = db.query(HealthCheck).filter(
        HealthCheck.server_id == server_id,
        HealthCheck.status == status
    ).order_by(HealthCheck.timestamp.desc()).limit(limit).all()
    
    return [
        {
            "status": c.status,
            "timestamp": c.timestamp
        }
        for c in checks
    ]

@app.get("/servers/{server_id}/uptime")
def get_uptime_matrix(server_id: int, current_user_id: int = Depends(get_current_user), db: Session = Depends(get_db)):
    server_obj = db.query(Server).filter(Server.server_id == server_id, Server.user_id == current_user_id).first()
    if not server_obj:
        raise HTTPException(status_code=404, detail="Server not found")
        
    now = datetime.now(timezone.utc)
    timeframes = {
        "24h": (now - timedelta(days=1)).isoformat(),
        "7d": (now - timedelta(days=7)).isoformat(),
        "14d": (now - timedelta(days=14)).isoformat(),
        "30d": (now - timedelta(days=30)).isoformat()
    }
    
    matrix = {}
    for label, cutoff_time in timeframes.items():
        total_checks = db.query(HealthCheck).filter(
            HealthCheck.server_id == server_id,
            HealthCheck.timestamp >= cutoff_time
        ).count()
        
        if total_checks == 0:
            matrix[label] = "100.00"
        else:
            online_checks = db.query(HealthCheck).filter(
                HealthCheck.server_id == server_id,
                HealthCheck.timestamp >= cutoff_time,
                HealthCheck.status == 1
            ).count()
            percentage = (online_checks / total_checks) * 100
            matrix[label] = f"{percentage:.2f}"
            
    return matrix

@app.get("/system/retention-stats")
def get_retention_stats(current_user_id: int = Depends(get_current_user), db: Session = Depends(get_db)):
    user_servers = db.query(Server.server_id).filter(Server.user_id == current_user_id).all()
    server_ids = [s[0] for s in user_servers]
    
    if not server_ids:
        return {
            "raw_count": 0,
            "hourly_count": 0,
            "oldest_raw": "None",
            "oldest_hourly": "None",
            "policy_raw": "30 Days (High-Resolution)",
            "policy_hourly": "15 Months (Hourly Aggregates)",
            "next_schedule": "Daily at 02:00 UTC"
        }
        
    raw_count = db.query(MetricRaw).filter(MetricRaw.server_id.in_(server_ids)).count()
    hourly_count = db.query(MetricHourly).filter(MetricHourly.server_id.in_(server_ids)).count()
    
    oldest_raw_row = db.query(MetricRaw.timestamp).filter(MetricRaw.server_id.in_(server_ids)).order_by(MetricRaw.timestamp.asc()).first()
    oldest_hourly_row = db.query(MetricHourly.timestamp).filter(MetricHourly.server_id.in_(server_ids)).order_by(MetricHourly.timestamp.asc()).first()
    
    return {
        "raw_count": raw_count,
        "hourly_count": hourly_count,
        "oldest_raw": oldest_raw_row[0] if oldest_raw_row else "None",
        "oldest_hourly": oldest_hourly_row[0] if oldest_hourly_row else "None",
        "policy_raw": "30 Days (High-Resolution)",
        "policy_hourly": "15 Months (Hourly Aggregates)",
        "next_schedule": "Daily at 02:00 UTC"
    }

def _provided_fields(model) -> set:
    """Return the fields the client explicitly sent, across pydantic v1/v2."""
    fields = getattr(model, "model_fields_set", None)
    if fields is None:
        fields = getattr(model, "__fields_set__", None)
    return set(fields) if fields else set()

def resolve_channel_server_id(db: Session, user_id: int, server_id: Optional[int]) -> Optional[int]:
    """Validate a channel's monitor target. None keeps the channel account-wide."""
    if server_id is None:
        return None
    monitor = db.query(Server.server_id).filter(
        Server.server_id == server_id,
        Server.user_id == user_id
    ).first()
    if not monitor:
        raise HTTPException(status_code=404, detail="Target monitor not found for this account")
    return server_id

@app.get("/notification-channels")
def get_notification_channels(current_user_id: int = Depends(get_current_user), db: Session = Depends(get_db)):
    channels = db.query(NotificationChannel).filter(NotificationChannel.user_id == current_user_id).all()
    return [
        {
            "id": c.id,
            "user_id": c.user_id,
            "server_id": c.server_id,
            "channel_type": c.channel_type,
            "destination_url": c.destination_url,
            "is_active": c.is_active
        }
        for c in channels
    ]

@app.post("/notification-channels")
def create_notification_channel(data: NotificationChannelCreate, current_user_id: int = Depends(get_current_user), db: Session = Depends(get_db)):
    clean_type = data.channel_type.strip().lower()
    clean_url = data.destination_url.strip()
    if not clean_type or not clean_url:
        raise HTTPException(status_code=400, detail="Channel type and destination are required")
        
    valid_types = ["email", "webhook", "discord", "slack", "telegram"]
    if clean_type not in valid_types:
        raise HTTPException(status_code=400, detail=f"Invalid channel type. Must be one of: {', '.join(valid_types)}")
        
    channel = NotificationChannel(
        user_id=current_user_id,
        server_id=resolve_channel_server_id(db, current_user_id, data.server_id),
        channel_type=clean_type,
        destination_url=clean_url,
        is_active=1 if data.is_active is None or data.is_active == 1 else 0
    )
    db.add(channel)
    db.commit()
    db.refresh(channel)
    return {
        "id": channel.id,
        "user_id": channel.user_id,
        "server_id": channel.server_id,
        "channel_type": channel.channel_type,
        "destination_url": channel.destination_url,
        "is_active": channel.is_active,
        "message": "Notification channel created successfully"
    }

@app.put("/notification-channels/{channel_id}")
def update_notification_channel(channel_id: int, data: NotificationChannelUpdate, current_user_id: int = Depends(get_current_user), db: Session = Depends(get_db)):
    channel = db.query(NotificationChannel).filter(
        NotificationChannel.id == channel_id,
        NotificationChannel.user_id == current_user_id
    ).first()
    if not channel:
        raise HTTPException(status_code=404, detail="Notification channel not found")
        
    if data.channel_type is not None:
        clean_type = data.channel_type.strip().lower()
        valid_types = ["email", "webhook", "discord", "slack", "telegram"]
        if clean_type not in valid_types:
            raise HTTPException(status_code=400, detail=f"Invalid channel type. Must be one of: {', '.join(valid_types)}")
        channel.channel_type = clean_type
        
    if data.destination_url is not None:
        clean_url = data.destination_url.strip()
        if not clean_url:
            raise HTTPException(status_code=400, detail="Destination cannot be empty")
        channel.destination_url = clean_url
        
    if data.is_active is not None:
        channel.is_active = 1 if data.is_active else 0

    if "server_id" in _provided_fields(data):
        channel.server_id = resolve_channel_server_id(db, current_user_id, data.server_id)
        
    db.commit()
    db.refresh(channel)
    return {
        "id": channel.id,
        "user_id": channel.user_id,
        "server_id": channel.server_id,
        "channel_type": channel.channel_type,
        "destination_url": channel.destination_url,
        "is_active": channel.is_active,
        "message": "Notification channel updated successfully"
    }

@app.delete("/notification-channels/{channel_id}")
def delete_notification_channel(channel_id: int, current_user_id: int = Depends(get_current_user), db: Session = Depends(get_db)):
    channel = db.query(NotificationChannel).filter(
        NotificationChannel.id == channel_id,
        NotificationChannel.user_id == current_user_id
    ).first()
    if not channel:
        raise HTTPException(status_code=404, detail="Notification channel not found")
        
    db.delete(channel)
    db.commit()
    return {"message": "Notification channel deleted successfully"}

@app.post("/notification-channels/{channel_id}/test")
async def test_notification_channel(channel_id: int, current_user_id: int = Depends(get_current_user), db: Session = Depends(get_db)):
    channel = db.query(NotificationChannel).filter(
        NotificationChannel.id == channel_id,
        NotificationChannel.user_id == current_user_id
    ).first()
    if not channel:
        raise HTTPException(status_code=404, detail="Notification channel not found")
        
    test_alert = {
        "server_id": 0,
        "user_id": current_user_id,
        "hostname": "test-node-pulsewatch",
        "server_role": "Diagnostic Probe",
        "target_address": "http://127.0.0.1:8000",
        "status": "UP",
        "previous_status": "DOWN",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "reason": "Test alert dispatched from the PulseWatch dashboard.",
        "message": "PulseWatch notification channel verification test"
    }
    
    async with httpx.AsyncClient(verify=ALERT_HTTP_VERIFY) as client:
        await dispatch_single_notification(client, {
            "id": channel.id,
            "channel_type": channel.channel_type,
            "destination_url": channel.destination_url
        }, test_alert)
        
    return {"message": f"Test alert dispatched to {channel.channel_type} channel ({channel.destination_url})"}

consecutive_failures: dict[int, int] = {}
CONSECUTIVE_FAILURES_THRESHOLD = 3
consecutive_anomalies: dict[int, int] = {}
CONSECUTIVE_ANOMALIES_THRESHOLD = 3
last_anomaly_alert_at: dict[int, float] = {}
ANOMALY_ALERT_COOLDOWN_SECONDS = 1800


def _build_triage_context(db: Session, transition: dict, batch_down_transitions: list[dict]) -> dict:
    server_id = transition["server_id"]
    user_id = transition.get("user_id")

    recent_checks = (
        db.query(HealthCheck)
        .filter(HealthCheck.server_id == server_id)
        .order_by(HealthCheck.timestamp.desc(), HealthCheck.id.desc())
        .limit(10)
        .all()
    )
    recent_readings = []
    for chk in reversed(recent_checks):
        telemetry = {}
        if chk.telemetry_json:
            try:
                telemetry = json.loads(chk.telemetry_json)
            except ValueError:
                telemetry = {}
        recent_readings.append(
            {
                "timestamp": chk.timestamp,
                "status": "UP" if chk.status == 1 else "DOWN",
                "latency_ms": extract_latency_ms(telemetry),
                "status_code": telemetry.get("status_code"),
                "error": telemetry.get("error"),
            }
        )

    cutoff_60s = (datetime.now(timezone.utc) - timedelta(seconds=60)).isoformat()
    concurrent_query = db.query(Incident).filter(
        Incident.server_id != server_id,
        Incident.started_at >= cutoff_60s,
    )
    if user_id is not None:
        concurrent_query = concurrent_query.filter(Incident.user_id == user_id)

    concurrent_names: list[str] = []
    seen_ids: set[int] = set()
    for inc in concurrent_query.all():
        if inc.server_id not in seen_ids:
            seen_ids.add(inc.server_id)
            concurrent_names.append(inc.hostname)
    for other in batch_down_transitions:
        other_id = other.get("server_id")
        if other_id != server_id and other.get("user_id") == user_id and other_id not in seen_ids:
            seen_ids.add(other_id)
            concurrent_names.append(other.get("hostname", f"Server-{other_id}"))

    return {
        "server_id": server_id,
        "hostname": transition.get("hostname"),
        "target_address": transition.get("target_address"),
        "monitor_type": transition.get("monitor_type", "http"),
        "status_code": transition.get("status_code"),
        "reason": transition.get("reason"),
        "recent_readings": recent_readings,
        "concurrent_failures": {
            "count": len(concurrent_names),
            "monitors": concurrent_names,
        },
    }


async def handle_outage_transitions_with_triage(transitions: list[dict]) -> None:
    """Enrich confirmed UP -> DOWN transitions with NVIDIA NIM triage, then dispatch alerts."""
    down_transitions = [t for t in transitions if t.get("status") == "DOWN"]
    triaged_user_ids: set[int] = set()

    for t in down_transitions:
        context = None
        db = SessionLocal()
        try:
            context = _build_triage_context(db, t, down_transitions)
        except Exception as exc:
            logger.warning("Failed to gather AI triage context for server #%s: %s", t.get("server_id"), exc)
        finally:
            db.close()

        if context is None:
            continue

        ai_summary, ai_suggested_action = await triage_incident(context)
        if ai_summary or ai_suggested_action:
            t["ai_summary"] = ai_summary
            t["ai_suggested_action"] = ai_suggested_action
            incident_id = t.get("incident_id")
            if incident_id is not None:
                db = SessionLocal()
                try:
                    inc = db.query(Incident).filter(Incident.id == incident_id).first()
                    if inc:
                        inc.ai_summary = ai_summary
                        inc.ai_suggested_action = ai_suggested_action
                        db.commit()
                        if t.get("user_id") is not None:
                            triaged_user_ids.add(t["user_id"])
                except Exception as exc:
                    db.rollback()
                    logger.warning("Failed to persist AI triage on incident #%s: %s", incident_id, exc)
                finally:
                    db.close()

    await dispatch_state_transition_alerts(transitions)

    for user_id in triaged_user_ids:
        if user_id not in ws_manager.connected_user_ids():
            continue
        db = SessionLocal()
        try:
            user_servers = db.query(Server).filter(Server.user_id == user_id).all()
            broadcast_servers = [serialize_server_summary(db, s) for s in user_servers]
        finally:
            db.close()
        await ws_manager.send_to_user(
            user_id,
            {
                "type": "SERVERS_UPDATE",
                "servers": broadcast_servers,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

async def check_single_server(client: httpx.AsyncClient, server_id: int, target_address: str, hostname: str, current_active: int, monitor_type: str = "http", port: Optional[int] = None, expected_status_code: int = 200, heartbeat_interval_seconds: Optional[int] = None, last_heartbeat_at: Optional[str] = None):
    target = (target_address or "").strip()
    status = 0
    cpu_usage = None
    ram_usage = None
    ssl_expiry_date = None
    ssl_days_remaining = None
    ssl_error = None
    probe_error = None
    telemetry = {"is_success": False}
    
    print(f"[PROBE] Checking server #{server_id} ('{hostname}') -> target: {target}", flush=True)

    monitor_type = (monitor_type or "http").lower()
    if monitor_type == "push":
        try:
            last = datetime.fromisoformat(last_heartbeat_at) if last_heartbeat_at else None
            grace = 30
            status = int(bool(last and heartbeat_interval_seconds and datetime.now(timezone.utc) - last.astimezone(timezone.utc) <= timedelta(seconds=heartbeat_interval_seconds + grace)))
            telemetry = {"last_heartbeat_at": last_heartbeat_at, "seconds_until_overdue": max(0, (heartbeat_interval_seconds or 0) + grace - (datetime.now(timezone.utc) - last).total_seconds()) if last else 0, "is_success": bool(status)}
        except (TypeError, ValueError):
            status = 0
    elif monitor_type in {"tcp", "ssh", "smtp"}:
        check_port = port or ({"ssh": 22, "smtp": 587}.get(monitor_type, 80))
        result = await check_tcp(target, check_port)
        status = int(result["ok"])
        telemetry = {"port": check_port, "handshake_time_ms": result.get("response_time_ms"), "response_time_ms": result.get("response_time_ms"), "is_success": bool(status), "error": result.get("error")}
    elif monitor_type == "dns":
        result = await check_dns(target)
        status = int(result["ok"])
        telemetry = {"record_type": "A", "resolved_value": result.get("resolved_value"), "lookup_time_ms": result.get("response_time_ms"), "is_success": bool(status), "error": result.get("error")}
    elif monitor_type == "ping":
        result = await check_ping(target)
        status = int(result["ok"])
        telemetry = {"latency_ms": result.get("response_time_ms"), "packet_loss_percent": 0 if status else 100, "is_success": bool(status), "error": result.get("error")}
    elif monitor_type in {"http", "head"}:
        result = await check_http(target, method="HEAD" if monitor_type == "head" else "GET", expected_code=expected_status_code)
        status = int(result["ok"])
        telemetry = {"status_code": result.get("status_code"), "response_time_ms": result.get("response_time_ms"), "is_success": bool(status), "error": result.get("error")}
    else:
        status = 0

    if monitor_type != "http":
        return {"server_id": server_id, "raw_status": status, "effective_active": status, "cpu_usage": None, "ram_usage": None, "ssl_expiry_date": None, "ssl_days_remaining": None, "ssl_error": None, "telemetry": telemetry}

    try:
        validated_target = await asyncio.to_thread(validate_and_resolve_target, target)

        if validated_target.scheme == "https":
            try:
                ssl_date, days_left, ssl_err = await asyncio.to_thread(
                    extract_ssl_expiry,
                    validated_target.resolved_ip,
                    validated_target.hostname,
                    validated_target.port,
                )
                ssl_expiry_date = ssl_date
                ssl_days_remaining = days_left
                if ssl_err:
                    ssl_error = ssl_err
                    ssl_days_remaining = 0
                    print(f"[SSL ERROR] Server #{server_id} ('{hostname}') TLS handshake failed: {ssl_err}", flush=True)
                elif ssl_days_remaining is not None:
                    print(f"[SSL INSPECTION] Server #{server_id} ('{hostname}') TLS certificate valid until {ssl_expiry_date} ({ssl_days_remaining} day(s) remaining)", flush=True)
            except Exception as e:
                ssl_error = str(e)
                ssl_days_remaining = 0
                print(f"[SSL ERROR] Server #{server_id} ('{hostname}') TLS check exception: {e}", flush=True)

        try:
            request = client.build_request(
                "GET",
                validated_target.pinned_url(),
                headers={"Host": validated_target.host_header()},
                timeout=5.0,
                extensions={"sni_hostname": validated_target.hostname},
            )
            req_started = time.perf_counter()
            response = await client.send(request, follow_redirects=False)
            elapsed_ms = round((time.perf_counter() - req_started) * 1000, 2)
            telemetry["status_code"] = response.status_code
            telemetry["response_time_ms"] = elapsed_ms
            telemetry["ssl_days_left"] = ssl_days_remaining
            if response.status_code == expected_status_code and not ssl_error:
                status = 1
            elif ssl_error:
                status = 0
                probe_error = ssl_error
            else:
                status = 0
                probe_error = f"Expected HTTP {expected_status_code}, got {response.status_code}"
            telemetry["is_success"] = status == 1
        except (httpx.ConnectError, ssl.SSLError, httpx.HTTPError) as e:
            status = 0
            probe_error = str(e) or e.__class__.__name__
            if not ssl_error and validated_target.scheme == "https":
                ssl_error = str(e)
                ssl_days_remaining = 0
                print(f"[SSL ERROR] Server #{server_id} ('{hostname}') HTTPS request failed: {e}", flush=True)

        try:
            agent_headers = {"Authorization": f"Bearer {AGENT_AUTH_TOKEN}"}
            agent_headers["Host"] = validated_target.host_header(port=8001, scheme="http")
            metric_request = client.build_request(
                "GET",
                validated_target.pinned_url(scheme="http", port=8001, path="/metrics", query=""),
                headers=agent_headers,
                timeout=3.0,
            )
            metric_response = await client.send(metric_request, follow_redirects=False)
            if metric_response.status_code == 200:
                metrics_data = metric_response.json()
                cpu_usage = metrics_data.get("cpu_usage")
                ram_usage = metrics_data.get("ram_usage")
        except Exception:
            pass
    except UnsafeTargetError as e:
        print(f"[PROBE BLOCKED] Server #{server_id} ('{hostname}') target rejected: {e}", flush=True)
        status = 0
        probe_error = f"Target rejected: {e}"
    except Exception:
        status = 0

    if not telemetry.get("error"):
        telemetry["error"] = probe_error or ssl_error

    if status == 1 and not ssl_error:
        prev_strikes = consecutive_failures.get(server_id, 0)
        consecutive_failures[server_id] = 0
        effective_active = 1
        if prev_strikes > 0:
            print(f"[PROBE RECOVERED] Server #{server_id} ('{hostname}') check succeeded. Failure strike counter reset from {prev_strikes} to 0.", flush=True)
        else:
            print(f"[PROBE OK] Server #{server_id} ('{hostname}') check succeeded (status=1). CPU: {cpu_usage}%, RAM: {ram_usage}%", flush=True)
    else:
        new_strikes = consecutive_failures.get(server_id, 0) + 1
        consecutive_failures[server_id] = new_strikes
        if new_strikes >= CONSECUTIVE_FAILURES_THRESHOLD:
            effective_active = 0
            print(f"[PROBE FAILED] Server #{server_id} ('{hostname}') check failed! Strike {new_strikes}/{CONSECUTIVE_FAILURES_THRESHOLD} -> marking DOWN (is_active=0).", flush=True)
        else:
            effective_active = current_active
            print(f"[PROBE FAILED] Server #{server_id} ('{hostname}') check failed! Strike {new_strikes}/{CONSECUTIVE_FAILURES_THRESHOLD} (debouncing flap, effective status={effective_active}).", flush=True)

    return {
        "server_id": server_id,
        "raw_status": status,
        "effective_active": effective_active,
        "cpu_usage": cpu_usage,
        "ram_usage": ram_usage,
        "ssl_expiry_date": ssl_expiry_date,
        "ssl_days_remaining": ssl_days_remaining,
        "ssl_error": ssl_error,
        "error": telemetry.get("error"),
        "telemetry": {**telemetry, "is_success": bool(status and not ssl_error)}
    }

async def async_monitoring_job():
    db = SessionLocal()
    try:
        servers = db.query(Server).all()
        server_list = [
            {
                "server_id": s.server_id,
                "user_id": s.user_id,
                "hostname": s.hostname,
                "server_role": s.server_role,
                "target_address": s.target_address,
                "monitor_type": s.monitor_type or "http",
                "port": s.port,
                "expected_status_code": s.expected_status_code or 200,
                "heartbeat_interval_seconds": s.heartbeat_interval_seconds,
                "last_heartbeat_at": s.last_heartbeat_at,
                "anomaly_alerts_enabled": bool(s.anomaly_alerts_enabled if s.anomaly_alerts_enabled is not None else True),
                "previous_active": s.is_active if s.is_active is not None else 1
            }
            for s in servers
        ]
    finally:
        db.close()

    if not server_list:
        print(f"[MONITORING] No servers found in database. Polling cycle skipped at {datetime.now(timezone.utc).isoformat()}.", flush=True)
        return

    print(f"[MONITORING] Starting concurrent polling cycle for {len(server_list)} server(s)...", flush=True)

    # Requests are pinned to resolved IPs while retaining the original Host/SNI.
    # Disable keep-alive reuse so a connection opened for one hostname cannot be
    # reused for another hostname that resolves to the same IP.
    limits = httpx.Limits(max_keepalive_connections=0, max_connections=100)
    async with httpx.AsyncClient(limits=limits, verify=True) as client:
        tasks = [
            check_single_server(
                client=client,
                server_id=s["server_id"],
                target_address=s["target_address"],
                hostname=s["hostname"],
                current_active=s["previous_active"],
                monitor_type=s["monitor_type"],
                port=s["port"],
                expected_status_code=s["expected_status_code"],
                heartbeat_interval_seconds=s["heartbeat_interval_seconds"],
                last_heartbeat_at=s["last_heartbeat_at"]
            )
            for s in server_list
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

    timestamp = datetime.now(timezone.utc).isoformat()
    transitions = []
    ssl_warnings = []
    anomaly_warnings = []

    for idx, res in enumerate(results):
        if isinstance(res, Exception) or not isinstance(res, dict):
            continue
        server_id = res["server_id"]
        res["is_anomaly"] = False
        res["anomaly_score"] = None
        if res.get("raw_status") == 1 and res.get("effective_active") == 1:
            telemetry_dict = res.get("telemetry") or {}
            latency_ms = extract_latency_ms(telemetry_dict)
            if latency_ms is not None:
                baseline_samples = None
                if anomaly_detector._get_valid_cached(server_id) is None:
                    baseline_db = SessionLocal()
                    try:
                        baseline_rows = (
                            baseline_db.query(HealthCheck)
                            .filter(HealthCheck.server_id == server_id, HealthCheck.status == 1)
                            .order_by(HealthCheck.timestamp.desc(), HealthCheck.id.desc())
                            .limit(500)
                            .all()
                        )
                        baseline_rows.reverse()
                        baseline_samples = extract_baseline_samples_from_rows(baseline_rows)
                    finally:
                        baseline_db.close()

                is_anomaly, anomaly_score = await anomaly_detector.score_check(
                    server_id=server_id,
                    latency_ms=latency_ms,
                    timestamp=timestamp,
                    baseline_samples=baseline_samples,
                )
                res["is_anomaly"] = is_anomaly
                res["anomaly_score"] = anomaly_score
                telemetry_dict["is_anomaly"] = is_anomaly
                telemetry_dict["anomaly_score"] = anomaly_score
                res["telemetry"] = telemetry_dict
    
    db = SessionLocal()
    try:
        for idx, res in enumerate(results):
            if isinstance(res, Exception) or not isinstance(res, dict):
                continue
            server_id = res["server_id"]
            effective_active = res["effective_active"]
            cpu = res["cpu_usage"]
            ram = res["ram_usage"]
            ssl_expiry_date = res.get("ssl_expiry_date")
            ssl_days_remaining = res.get("ssl_days_remaining")
            is_anomaly = bool(res.get("is_anomaly", False))
            anomaly_score = res.get("anomaly_score")
            telemetry_dict = res.get("telemetry") or {}
            
            s_info = server_list[idx]
            prev_active = s_info["previous_active"]
            probe_reason = res.get("error") or telemetry_dict.get("error")

            if prev_active == 1 and effective_active == 0:
                print(f"[STATE TRANSITION] Outage detected: Server #{server_id} ('{s_info.get('hostname')}') transitioned from UP -> DOWN!", flush=True)
                consecutive_anomalies[server_id] = 0
                incident_reason = probe_reason or "Health check failed; the target did not return a healthy response."
                incident = Incident(
                    server_id=server_id,
                    user_id=s_info.get("user_id"),
                    hostname=s_info.get("hostname", f"Server-{server_id}"),
                    target_address=s_info.get("target_address", ""),
                    status="DOWN",
                    status_code=telemetry_dict.get("status_code"),
                    reason=incident_reason,
                    started_at=timestamp,
                )
                db.add(incident)
                db.flush()
                transitions.append({
                    "incident_id": incident.id,
                    "server_id": server_id,
                    "user_id": s_info.get("user_id"),
                    "hostname": s_info.get("hostname", f"Server-{server_id}"),
                    "server_role": s_info.get("server_role", "Server"),
                    "target_address": s_info.get("target_address", ""),
                    "monitor_type": s_info.get("monitor_type", "http"),
                    "status_code": telemetry_dict.get("status_code"),
                    "status": "DOWN",
                    "previous_status": "UP",
                    "timestamp": timestamp,
                    "reason": incident_reason,
                    "message": f"Server '{s_info.get('hostname')}' is DOWN: {probe_reason or 'health check failed'}"
                })
            elif prev_active == 0 and effective_active == 1:
                print(f"[STATE TRANSITION] Recovery detected: Server #{server_id} ('{s_info.get('hostname')}') transitioned from DOWN -> UP!", flush=True)
                open_incidents = (
                    db.query(Incident)
                    .filter(Incident.server_id == server_id, Incident.status == "DOWN", Incident.resolved_at.is_(None))
                    .all()
                )
                for open_inc in open_incidents:
                    open_inc.status = "RESOLVED"
                    open_inc.resolved_at = timestamp
                transitions.append({
                    "server_id": server_id,
                    "user_id": s_info.get("user_id"),
                    "hostname": s_info.get("hostname", f"Server-{server_id}"),
                    "server_role": s_info.get("server_role", "Server"),
                    "target_address": s_info.get("target_address", ""),
                    "status": "UP",
                    "previous_status": "DOWN",
                    "timestamp": timestamp,
                    "reason": "Health check is passing again.",
                    "message": f"Server '{s_info.get('hostname')}' recovered to UP"
                })

            if effective_active == 1 and is_anomaly:
                anomaly_streak = consecutive_anomalies.get(server_id, 0) + 1
                consecutive_anomalies[server_id] = anomaly_streak
                if anomaly_streak >= CONSECUTIVE_ANOMALIES_THRESHOLD and s_info.get("anomaly_alerts_enabled", True):
                    now_mono = time.monotonic()
                    last_sent = last_anomaly_alert_at.get(server_id)
                    if last_sent is None or (now_mono - last_sent) >= ANOMALY_ALERT_COOLDOWN_SECONDS:
                        last_anomaly_alert_at[server_id] = now_mono
                        latency_val = extract_latency_ms(telemetry_dict)
                        latency_desc = f"{latency_val}ms" if latency_val is not None else "elevated"
                        score_desc = f"{anomaly_score:.4f}" if anomaly_score is not None else "n/a"
                        print(f"[ANOMALY ALERT] Server #{server_id} ('{s_info.get('hostname')}') recorded {anomaly_streak} consecutive anomalies.", flush=True)
                        anomaly_warnings.append({
                            "server_id": server_id,
                            "user_id": s_info.get("user_id"),
                            "hostname": s_info.get("hostname", f"Server-{server_id}"),
                            "server_role": s_info.get("server_role", "Server"),
                            "target_address": s_info.get("target_address", ""),
                            "alert_type": "ANOMALY_DEGRADATION",
                            "status": "DEGRADED / ANOMALY DETECTED",
                            "previous_status": "UP",
                            "anomaly_score": anomaly_score,
                            "latency_ms": latency_val,
                            "timestamp": timestamp,
                            "reason": f"Silent latency degradation detected ({anomaly_streak} consecutive Isolation Forest anomalies; latest latency {latency_desc}, score {score_desc}).",
                            "message": f"Server '{s_info.get('hostname')}' degraded: anomalous latency ({latency_desc})"
                        })
            else:
                consecutive_anomalies[server_id] = 0

            if ssl_days_remaining is not None:
                dispatched_set = ssl_alerts_dispatched.setdefault(server_id, set())
                if ssl_days_remaining > 30:
                    dispatched_set.clear()
                else:
                    for threshold in (30, 14, 7):
                        if ssl_days_remaining <= threshold and threshold not in dispatched_set:
                            dispatched_set.add(threshold)
                            print(f"[SSL WARNING] Server #{server_id} ('{s_info.get('hostname')}') certificate expires in {ssl_days_remaining} days (<= {threshold}d threshold)!", flush=True)
                            ssl_warnings.append({
                                "server_id": server_id,
                                "user_id": s_info.get("user_id"),
                                "hostname": s_info.get("hostname", f"Server-{server_id}"),
                                "server_role": s_info.get("server_role", "Server"),
                                "target_address": s_info.get("target_address", ""),
                                "alert_type": "SSL_EXPIRATION_WARNING",
                                "status": f"SSL EXPIRING IN {ssl_days_remaining} DAYS",
                                "ssl_expiry_date": ssl_expiry_date,
                                "ssl_days_remaining": ssl_days_remaining,
                                "threshold_days": threshold,
                                "timestamp": timestamp,
                                "message": f"SSL certificate for '{s_info.get('hostname')}' expires in {ssl_days_remaining} day(s) on {ssl_expiry_date}."
                            })

            server_obj = db.query(Server).filter(Server.server_id == server_id).first()
            if server_obj:
                server_obj.is_active = effective_active
                if ssl_expiry_date is not None:
                    server_obj.ssl_expiry_date = ssl_expiry_date
                    server_obj.ssl_days_remaining = ssl_days_remaining

            hc = HealthCheck(
                server_id=server_id,
                status=effective_active,
                timestamp=timestamp,
                cpu_usage=cpu,
                ram_usage=ram,
                telemetry_json=json.dumps(telemetry_dict),
                is_anomaly=is_anomaly,
                anomaly_score=anomaly_score,
            )
            db.add(hc)

            mr = MetricRaw(
                server_id=server_id,
                status=effective_active,
                timestamp=timestamp,
                cpu_usage=cpu,
                ram_usage=ram
            )
            db.add(mr)

        db.commit()
    except Exception as e:
        db.rollback()
        print(f"[MONITORING ERROR] Failed to save batch metrics: {e}", flush=True)
    finally:
        db.close()

    pending_alert_tasks = []
    if transitions:
        pending_alert_tasks.append(asyncio.create_task(handle_outage_transitions_with_triage(transitions)))

    if ssl_warnings:
        pending_alert_tasks.append(asyncio.create_task(dispatch_state_transition_alerts(ssl_warnings)))

    if anomaly_warnings:
        pending_alert_tasks.append(asyncio.create_task(dispatch_state_transition_alerts(anomaly_warnings)))

    try:
        metrics_map = {
            r["server_id"]: {
                "cpu_usage": r.get("cpu_usage"),
                "ram_usage": r.get("ram_usage"),
                "status": r.get("effective_active"),
                "ssl_days_remaining": r.get("ssl_days_remaining"),
                "ssl_expiry_date": r.get("ssl_expiry_date"),
                "is_anomaly": r.get("is_anomaly", False),
                "anomaly_score": r.get("anomaly_score"),
            }
            for r in results if isinstance(r, dict)
        }

        for user_id in ws_manager.connected_user_ids():
            db = SessionLocal()
            try:
                user_servers = db.query(Server).filter(Server.user_id == user_id).all()
                broadcast_servers = [serialize_server_summary(db, s) for s in user_servers]
                user_server_ids = {s.server_id for s in user_servers}
                user_metrics = {
                    server_id: metric
                    for server_id, metric in metrics_map.items()
                    if server_id in user_server_ids
                }
            finally:
                db.close()

            await ws_manager.send_to_user(user_id, {
                "type": "SERVERS_UPDATE",
                "servers": broadcast_servers,
                "metrics": user_metrics,
                "timestamp": timestamp
            })
    except Exception as e:
        print(f"[WEBSOCKET BROADCAST ERROR] {e}", flush=True)

    if pending_alert_tasks:
        await asyncio.gather(*pending_alert_tasks, return_exceptions=True)

    print(f"[MONITORING] Finished cycle for {len(server_list)} server(s) at {timestamp}.", flush=True)

def monitoring_job():
    try:
        asyncio.run(async_monitoring_job())
    except Exception as e:
        print(f"[MONITORING LOOP ERROR] {e}", flush=True)

def process_historical_data():
    cutoff_30d = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    cutoff_15m = (datetime.now(timezone.utc) - timedelta(days=456)).isoformat()
    
    db = SessionLocal()
    try:
        is_postgres = "postgresql" in str(engine.url)
        if is_postgres:
            db.execute(
                text("""
                INSERT INTO metrics_hourly (server_id, timestamp, avg_cpu, avg_ram)
                SELECT server_id, to_char(to_timestamp(timestamp, 'YYYY-MM-DD"T"HH24:MI:SS'), 'YYYY-MM-DD HH24:00:00'), AVG(cpu_usage), AVG(ram_usage)
                FROM metrics_raw
                WHERE timestamp < :cutoff_30d
                GROUP BY server_id, to_char(to_timestamp(timestamp, 'YYYY-MM-DD"T"HH24:MI:SS'), 'YYYY-MM-DD HH24:00:00')
                """),
                {"cutoff_30d": cutoff_30d}
            )
        else:
            db.execute(
                text("""
                INSERT INTO metrics_hourly (server_id, timestamp, avg_cpu, avg_ram)
                SELECT server_id, strftime('%Y-%m-%d %H:00:00', timestamp), AVG(cpu_usage), AVG(ram_usage)
                FROM metrics_raw
                WHERE timestamp < :cutoff_30d
                GROUP BY server_id, strftime('%Y-%m-%d %H:00:00', timestamp)
                """),
                {"cutoff_30d": cutoff_30d}
            )
        db.query(MetricRaw).filter(MetricRaw.timestamp < cutoff_30d).delete(synchronize_session=False)
        db.query(HealthCheck).filter(HealthCheck.timestamp < cutoff_30d).delete(synchronize_session=False)
        db.query(MetricHourly).filter(MetricHourly.timestamp < cutoff_15m).delete(synchronize_session=False)
        db.commit()
        print(f"Historical data processed: rollup and purge completed at {datetime.now(timezone.utc).isoformat()}", flush=True)
    except Exception as e:
        db.rollback()
        print(f"[ROLLUP ERROR] Failed to process historical data: {e}", flush=True)
    finally:
        db.close()

scheduler.add_job(
    monitoring_job, 
    'interval', 
    seconds=30, 
    misfire_grace_time=15,
    max_instances=1,
    coalesce=True,
    next_run_time=datetime.now(timezone.utc)
)
scheduler.add_job(
    process_historical_data,
    'cron',
    hour=2,
    minute=0
)
