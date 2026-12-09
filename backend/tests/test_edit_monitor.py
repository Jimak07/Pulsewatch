"""Tests for editing monitors without losing history or breaking 3-strike debouncing."""

import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import socket
import sys
import tempfile

import pytest
from fastapi.testclient import TestClient


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

TEST_DIR = Path(tempfile.mkdtemp(prefix="pulsewatch-edit-tests-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(TEST_DIR / 'edit_monitor.db').as_posix()}"
os.environ["JWT_SECRET_KEY"] = "test-jwt-secret-key-with-at-least-32-bytes"
os.environ["AGENT_AUTH_TOKEN"] = "test-agent-token"
os.environ["ALLOWED_ORIGINS"] = "https://testserver"

import main  # noqa: E402
from database import Base, HealthCheck, Incident, MetricHourly, MetricRaw, NotificationChannel, Server, SessionLocal, User, engine  # noqa: E402


def _public_dns_results(host, port, *args, **kwargs):
    if host == "127.0.0.1":
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port or 80))]
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port or 443))]


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    main.anomaly_detector.invalidate()
    main.consecutive_failures.clear()
    main.consecutive_anomalies.clear()
    main.last_anomaly_alert_at.clear()
    monkeypatch.setattr(main, "acquire_scheduler_lock", lambda: False)
    monkeypatch.setattr("target_security.socket.getaddrinfo", _public_dns_results)
    yield
    main.anomaly_detector.invalidate()
    main.consecutive_failures.clear()
    main.consecutive_anomalies.clear()
    main.last_anomaly_alert_at.clear()
    Base.metadata.drop_all(bind=engine)


def create_user(username="edit-owner"):
    db = SessionLocal()
    try:
        user = User(
            username=username,
            password_hash=main.hash_password("Secure1!"),
            email=f"{username}@example.com",
            session_version=0,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user.id
    finally:
        db.close()


def login_client(username="edit-owner"):
    client = TestClient(main.app, base_url="https://testserver")
    res = client.post("/login", json={"username": username, "password": "Secure1!"})
    assert res.status_code == 200
    return client


def test_patch_monitor_updates_fields_channels_and_preserves_history(monkeypatch):
    user_id = create_user("owner")
    now_iso = datetime.now(timezone.utc).isoformat()

    db = SessionLocal()
    try:
        monitor = Server(
            user_id=user_id,
            hostname="old-api",
            server_role="Web",
            target_address="https://old.example.com/health",
            monitor_type="http",
            expected_status_code=200,
            is_active=1,
            anomaly_alerts_enabled=True,
        )
        db.add(monitor)
        db.flush()
        server_id = monitor.server_id

        ch_keep = NotificationChannel(
            user_id=user_id,
            server_id=None,
            channel_type="webhook",
            destination_url="https://hooks.test/route-a",
            is_active=1,
        )
        ch_unpin = NotificationChannel(
            user_id=user_id,
            server_id=server_id,
            channel_type="slack",
            destination_url="https://hooks.test/route-b",
            is_active=1,
        )
        db.add_all([ch_keep, ch_unpin])
        db.add(HealthCheck(server_id=server_id, status=1, timestamp=now_iso, telemetry_json=json.dumps({"response_time_ms": 110.0})))
        db.add(MetricRaw(server_id=server_id, status=1, timestamp=now_iso))
        db.add(MetricHourly(server_id=server_id, timestamp=now_iso, avg_cpu=12.0, avg_ram=34.0))
        db.add(Incident(server_id=server_id, user_id=user_id, hostname="old-api", target_address="https://old.example.com/health", status="RESOLVED", reason="Timeout", started_at=now_iso, resolved_at=now_iso))
        db.commit()
        ch_keep_id = ch_keep.id
        ch_unpin_id = ch_unpin.id
    finally:
        db.close()

    invalidated = []
    monkeypatch.setattr(main.anomaly_detector, "invalidate", lambda sid=None: invalidated.append(sid))

    with login_client("owner") as client:
        res = client.patch(
            f"/servers/{server_id}",
            json={
                "hostname": "new-api",
                "server_role": "Edge API",
                "target_address": "https://new.example.com/status",
                "type": "http",
                "expected_status_code": 204,
                "anomaly_alerts_enabled": False,
                "notification_channel_ids": [ch_keep_id],
            },
        )
        assert res.status_code == 200
        payload = res.json()
        assert payload["hostname"] == "new-api"
        assert payload["server_role"] == "Edge API"
        assert payload["target_address"] == "https://new.example.com/status"
        assert payload["expected_status_code"] == 204
        assert payload["anomaly_alerts_enabled"] is False
        assert payload["is_active"] == 1
        assert payload["notification_channel_ids"] == [ch_keep_id]

    assert server_id in invalidated

    db = SessionLocal()
    try:
        assert db.query(HealthCheck).filter(HealthCheck.server_id == server_id).count() == 1
        assert db.query(MetricRaw).filter(MetricRaw.server_id == server_id).count() == 1
        assert db.query(MetricHourly).filter(MetricHourly.server_id == server_id).count() == 1
        assert db.query(Incident).filter(Incident.server_id == server_id).count() == 1
        assert db.query(NotificationChannel).filter(NotificationChannel.id == ch_keep_id).first().server_id == server_id
        assert db.query(NotificationChannel).filter(NotificationChannel.id == ch_unpin_id).first().server_id is None
    finally:
        db.close()


def test_edit_monitor_enforces_ownership_and_target_validation():
    owner_id = create_user("owner")
    other_id = create_user("other")

    db = SessionLocal()
    try:
        foreign_monitor = Server(
            user_id=other_id,
            hostname="foreign",
            server_role="Web",
            target_address="https://foreign.example.com",
            monitor_type="http",
            is_active=1,
        )
        own_monitor = Server(
            user_id=owner_id,
            hostname="mine",
            server_role="Web",
            target_address="https://mine.example.com",
            monitor_type="http",
            is_active=1,
        )
        foreign_channel = NotificationChannel(
            user_id=other_id,
            channel_type="webhook",
            destination_url="https://hooks.test/foreign",
            is_active=1,
        )
        db.add_all([foreign_monitor, own_monitor, foreign_channel])
        db.commit()
        foreign_id = foreign_monitor.server_id
        own_id = own_monitor.server_id
        foreign_channel_id = foreign_channel.id
    finally:
        db.close()

    with login_client("owner") as client:
        # Cannot edit another user's monitor
        res = client.patch(f"/servers/{foreign_id}", json={"hostname": "hijacked"})
        assert res.status_code == 404

        # Cannot assign another user's notification channel
        res = client.patch(f"/servers/{own_id}", json={"notification_channel_ids": [foreign_channel_id]})
        assert res.status_code == 404

        # Rejects SSRF loopback / metadata URLs using the same creation validation
        res = client.put(f"/servers/{own_id}", json={"target_address": "http://127.0.0.1:8080/internal"})
        assert res.status_code == 400


def test_editing_url_to_broken_target_triggers_3_strike_outage(monkeypatch):
    user_id = create_user("debounce-owner")

    with login_client("debounce-owner") as client:
        create_res = client.post(
            "/servers",
            json={
                "hostname": "checkout",
                "server_role": "API",
                "target_address": "https://healthy.example.com/health",
                "type": "http",
            },
        )
        assert create_res.status_code == 200
        server_id = create_res.json()["server_id"]

        # Edit URL to a failing endpoint while monitor is UP (is_active == 1)
        edit_res = client.patch(
            f"/servers/{server_id}",
            json={"target_address": "https://broken.example.com/health"},
        )
        assert edit_res.status_code == 200
        assert edit_res.json()["is_active"] == 1

    dispatched = []

    async def fake_triage(transitions):
        dispatched.extend(transitions)

    async def failing_probe(**kwargs):
        sid = kwargs["server_id"]
        strikes = main.consecutive_failures.get(sid, 0) + 1
        main.consecutive_failures[sid] = strikes
        effective = 0 if strikes >= main.CONSECUTIVE_FAILURES_THRESHOLD else kwargs["current_active"]
        return {
            "server_id": sid,
            "raw_status": 0,
            "effective_active": effective,
            "cpu_usage": None,
            "ram_usage": None,
            "ssl_expiry_date": None,
            "ssl_days_remaining": None,
            "ssl_error": None,
            "error": "Expected HTTP 200, got 503",
            "telemetry": {"status_code": 503, "is_success": False, "error": "Expected HTTP 200, got 503"},
        }

    monkeypatch.setattr(main, "handle_outage_transitions_with_triage", fake_triage)
    monkeypatch.setattr(main, "check_single_server", failing_probe)

    # 1st and 2nd failed polls debounce without transitioning UP -> DOWN
    asyncio.run(main.async_monitoring_job())
    asyncio.run(main.async_monitoring_job())
    assert dispatched == []

    # 3rd failed poll triggers real UP -> DOWN transition & alert dispatch
    asyncio.run(main.async_monitoring_job())
    assert len(dispatched) == 1
    assert dispatched[0]["status"] == "DOWN"
    assert dispatched[0]["target_address"] == "https://broken.example.com/health"
