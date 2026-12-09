"""Unit and integration tests for Isolation Forest anomaly detection and NVIDIA NIM AI triage."""

import asyncio
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sys
import tempfile

import httpx
import pytest
from fastapi.testclient import TestClient


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

TEST_DIR = Path(tempfile.mkdtemp(prefix="pulsewatch-ai-tests-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(TEST_DIR / 'ai_features.db').as_posix()}"
os.environ["JWT_SECRET_KEY"] = "test-jwt-secret-key-with-at-least-32-bytes"
os.environ["AGENT_AUTH_TOKEN"] = "test-agent-token"
os.environ["ALLOWED_ORIGINS"] = "https://testserver"

import main  # noqa: E402
from database import Base, HealthCheck, Incident, NotificationChannel, Server, SessionLocal, User, engine  # noqa: E402
from services.ai_triage import triage_incident  # noqa: E402
from services.anomaly_detector import AnomalyDetectorService  # noqa: E402


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    main.anomaly_detector.invalidate()
    main.consecutive_failures.clear()
    main.consecutive_anomalies.clear()
    main.last_anomaly_alert_at.clear()
    monkeypatch.setattr(main, "acquire_scheduler_lock", lambda: False)
    monkeypatch.setattr(main, "ALERT_DISPATCH_BACKOFF_SECONDS", 0)
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    yield
    main.anomaly_detector.invalidate()
    main.consecutive_failures.clear()
    main.consecutive_anomalies.clear()
    main.last_anomaly_alert_at.clear()
    Base.metadata.drop_all(bind=engine)


def create_user(username="ai-user"):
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


def create_monitor(user_id, hostname="api-edge", anomaly_alerts_enabled=True):
    db = SessionLocal()
    try:
        monitor = Server(
            user_id=user_id,
            hostname=hostname,
            server_role="API",
            target_address=f"https://{hostname}.example.com/health",
            monitor_type="http",
            is_active=1,
            anomaly_alerts_enabled=anomaly_alerts_enabled,
        )
        db.add(monitor)
        db.commit()
        db.refresh(monitor)
        return monitor.server_id
    finally:
        db.close()


def seed_normal_samples(count=40, base_ms=120.0):
    now = datetime.now(timezone.utc)
    samples = []
    for i in range(count):
        ts = (now - timedelta(minutes=(count - i))).isoformat()
        latency = base_ms + ((i % 5) - 2) * 1.5
        samples.append((latency, ts))
    return samples


def test_isolation_forest_cold_start_guard():
    detector = AnomalyDetectorService()
    short_baseline = seed_normal_samples(count=20)
    is_anomaly, score = asyncio.run(
        detector.score_check(
            server_id=101,
            latency_ms=950.0,
            timestamp=datetime.now(timezone.utc).isoformat(),
            baseline_samples=short_baseline,
        )
    )
    assert is_anomaly is False
    assert score is None


def test_isolation_forest_flags_sharp_latency_spike_after_40_normal_readings():
    detector = AnomalyDetectorService()
    baseline = seed_normal_samples(count=40, base_ms=120.0)
    now_iso = datetime.now(timezone.utc).isoformat()

    normal_anomaly, normal_score = asyncio.run(
        detector.score_check(
            server_id=1,
            latency_ms=121.0,
            timestamp=now_iso,
            baseline_samples=baseline,
        )
    )
    assert normal_anomaly is False
    assert isinstance(normal_score, float)

    spike_anomaly, spike_score = asyncio.run(
        detector.score_check(
            server_id=1,
            latency_ms=950.0,
            timestamp=now_iso,
        )
    )
    assert spike_anomaly is True
    assert isinstance(spike_score, float)
    assert spike_score < 0


def test_worker_debounces_anomalies_and_respects_cooldown(monkeypatch):
    user_id = create_user("anomaly-owner")
    server_id = create_monitor(user_id, "lat-api", anomaly_alerts_enabled=True)

    db = SessionLocal()
    try:
        for latency, ts in seed_normal_samples(count=40, base_ms=120.0):
            db.add(
                HealthCheck(
                    server_id=server_id,
                    status=1,
                    timestamp=ts,
                    telemetry_json=json.dumps({"status_code": 200, "response_time_ms": latency, "is_success": True}),
                    is_anomaly=False,
                )
            )
        db.commit()
    finally:
        db.close()

    dispatched_batches = []

    async def fake_dispatch(alerts):
        dispatched_batches.append(list(alerts))

    async def fake_probe(**kwargs):
        return {
            "server_id": kwargs["server_id"],
            "raw_status": 1,
            "effective_active": 1,
            "cpu_usage": None,
            "ram_usage": None,
            "ssl_expiry_date": None,
            "ssl_days_remaining": None,
            "ssl_error": None,
            "error": None,
            "telemetry": {"status_code": 200, "response_time_ms": 950.0, "is_success": True},
        }

    monkeypatch.setattr(main, "dispatch_state_transition_alerts", fake_dispatch)
    monkeypatch.setattr(main, "check_single_server", fake_probe)

    # First 2 anomalous pings should debounce without dispatching an alert.
    asyncio.run(main.async_monitoring_job())
    asyncio.run(main.async_monitoring_job())
    assert dispatched_batches == []

    # 3rd consecutive anomalous ping triggers the DEGRADED warning.
    asyncio.run(main.async_monitoring_job())
    assert len(dispatched_batches) == 1
    assert dispatched_batches[0][0]["alert_type"] == "ANOMALY_DEGRADATION"
    assert dispatched_batches[0][0]["status"] == "DEGRADED / ANOMALY DETECTED"

    # 4th ping within 30-minute cooldown must not repeat-fire.
    asyncio.run(main.async_monitoring_job())
    assert len(dispatched_batches) == 1


def test_ai_triage_missing_key_falls_back_gracefully_without_blocking_alert(monkeypatch):
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)

    summary, action = asyncio.run(
        triage_incident(
            {
                "hostname": "checkout-api",
                "target_address": "https://checkout.example.com/health",
                "status_code": 503,
                "reason": "Expected HTTP 200, got 503",
                "recent_readings": [],
                "concurrent_failures": {"count": 0, "monitors": []},
            }
        )
    )
    assert summary is None
    assert action is None

    user_id = create_user("fallback-owner")
    server_id = create_monitor(user_id, "checkout-api")
    db = SessionLocal()
    try:
        db.add(
            NotificationChannel(
                user_id=user_id,
                server_id=server_id,
                channel_type="webhook",
                destination_url="https://hooks.test/outage",
                is_active=1,
            )
        )
        inc = Incident(
            server_id=server_id,
            user_id=user_id,
            hostname="checkout-api",
            target_address="https://checkout.example.com/health",
            status="DOWN",
            status_code=503,
            reason="Expected HTTP 200, got 503",
            started_at=datetime.now(timezone.utc).isoformat(),
        )
        db.add(inc)
        db.commit()
        db.refresh(inc)
        inc_id = inc.id
    finally:
        db.close()

    sent_payloads = []

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc_info):
            return False

        async def post(self, url, json=None, **kwargs):
            sent_payloads.append((url, json))
            return httpx.Response(200, json={"ok": True})

    monkeypatch.setattr(main.httpx, "AsyncClient", FakeAsyncClient)

    asyncio.run(
        main.handle_outage_transitions_with_triage(
            [
                {
                    "incident_id": inc_id,
                    "server_id": server_id,
                    "user_id": user_id,
                    "hostname": "checkout-api",
                    "server_role": "API",
                    "target_address": "https://checkout.example.com/health",
                    "status": "DOWN",
                    "previous_status": "UP",
                    "status_code": 503,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "reason": "Expected HTTP 200, got 503",
                }
            ]
        )
    )

    assert len(sent_payloads) == 1
    assert sent_payloads[0][0] == "https://hooks.test/outage"
    assert sent_payloads[0][1]["status"] == "DOWN"
    assert "ai_summary" not in sent_payloads[0][1]


def test_ai_triage_timeout_falls_back_gracefully(monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test-key")
    monkeypatch.setenv("AI_TRIAGE_TIMEOUT_SECONDS", "0.5")

    def handler(request):
        raise httpx.ReadTimeout("NIM request timed out", request=request)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await triage_incident(
                {
                    "hostname": "payments-api",
                    "target_address": "https://payments.example.com/health",
                    "status_code": None,
                    "reason": "ConnectTimeout",
                    "recent_readings": [],
                    "concurrent_failures": {"count": 1, "monitors": ["auth-api"]},
                },
                client=client,
            )

    summary, action = asyncio.run(run())
    assert summary is None
    assert action is None


def test_ai_triage_mocked_nim_persists_and_enriches_discord_and_slack_alerts(monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test-key")
    monkeypatch.setenv("NVIDIA_NIM_BASE_URL", "https://nim.mock.local/v1")

    user_id = create_user("nim-owner")
    api_id = create_monitor(user_id, "orders-api")
    db_id = create_monitor(user_id, "orders-db")

    now = datetime.now(timezone.utc)
    db = SessionLocal()
    try:
        db.add(
            NotificationChannel(
                user_id=user_id,
                server_id=api_id,
                channel_type="discord",
                destination_url="https://discord.test/webhook",
                is_active=1,
            )
        )
        db.add(
            NotificationChannel(
                user_id=user_id,
                server_id=api_id,
                channel_type="slack",
                destination_url="https://slack.test/webhook",
                is_active=1,
            )
        )
        # Seed a concurrent outage within 60s and historical telemetry.
        db.add(
            Incident(
                server_id=db_id,
                user_id=user_id,
                hostname="orders-db",
                target_address="https://orders-db.example.com",
                status="DOWN",
                reason="Connection refused",
                started_at=(now - timedelta(seconds=15)).isoformat(),
            )
        )
        db.add(
            HealthCheck(
                server_id=api_id,
                status=1,
                timestamp=(now - timedelta(seconds=30)).isoformat(),
                telemetry_json=json.dumps({"status_code": 200, "response_time_ms": 145.2}),
            )
        )
        inc = Incident(
            server_id=api_id,
            user_id=user_id,
            hostname="orders-api",
            target_address="https://orders.example.com/health",
            status="DOWN",
            status_code=503,
            reason="Expected HTTP 200, got 503",
            started_at=now.isoformat(),
        )
        db.add(inc)
        db.commit()
        db.refresh(inc)
        inc_id = inc.id
    finally:
        db.close()

    nim_requests = []
    outbound_alerts = []

    def transport_handler(request):
        body = json.loads(request.content.decode())
        if str(request.url).startswith("https://nim.mock.local"):
            nim_requests.append(body)
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "root_cause": "Upstream HTTP 503 coincides with orders-db failing 15s earlier, indicating a downstream dependency outage.",
                                        "next_step": "Check orders-db connectivity and orders-api upstream pool logs.",
                                    }
                                )
                            }
                        }
                    ]
                },
            )
        outbound_alerts.append((str(request.url), body))
        return httpx.Response(204)

    shared_transport = httpx.MockTransport(transport_handler)
    real_async_client = httpx.AsyncClient

    class MockAsyncClient:
        def __init__(self, *args, **kwargs):
            self._client = real_async_client(transport=shared_transport)

        async def __aenter__(self):
            return self._client

        async def __aexit__(self, *exc_info):
            await self._client.aclose()
            return False

        async def post(self, *args, **kwargs):
            return await self._client.post(*args, **kwargs)

        async def aclose(self):
            await self._client.aclose()

    monkeypatch.setattr("services.ai_triage.httpx.AsyncClient", MockAsyncClient)
    monkeypatch.setattr(main.httpx, "AsyncClient", MockAsyncClient)

    asyncio.run(
        main.handle_outage_transitions_with_triage(
            [
                {
                    "incident_id": inc_id,
                    "server_id": api_id,
                    "user_id": user_id,
                    "hostname": "orders-api",
                    "server_role": "API",
                    "target_address": "https://orders.example.com/health",
                    "monitor_type": "http",
                    "status_code": 503,
                    "status": "DOWN",
                    "previous_status": "UP",
                    "timestamp": now.isoformat(),
                    "reason": "Expected HTTP 200, got 503",
                },
                {
                    "server_id": db_id,
                    "user_id": user_id,
                    "hostname": "orders-db",
                    "server_role": "DB",
                    "target_address": "https://orders-db.example.com",
                    "status": "UP",
                    "previous_status": "DOWN",
                    "timestamp": now.isoformat(),
                    "reason": "Health check is passing again.",
                },
            ]
        )
    )

    # Triggered ONLY once (for the DOWN transition, not for the UP recovery).
    assert len(nim_requests) == 1
    assert "orders-db" in nim_requests[0]["messages"][1]["content"]

    # Saved onto the Incident row.
    db = SessionLocal()
    try:
        saved_inc = db.query(Incident).filter(Incident.id == inc_id).first()
        assert "orders-db" in saved_inc.ai_summary
        assert "orders-db connectivity" in saved_inc.ai_suggested_action
    finally:
        db.close()

    # Delivered to Discord embed and Slack blocks/text.
    discord_payload = next(p for u, p in outbound_alerts if "discord.test" in u)
    discord_fields = {f["name"]: f["value"] for f in discord_payload["embeds"][0]["fields"]}
    assert "orders-db" in discord_fields["AI Root Cause"]
    assert "orders-db connectivity" in discord_fields["AI Suggested Action"]

    slack_payload = next(p for u, p in outbound_alerts if "slack.test" in u)
    assert "*AI Root Cause:*" in slack_payload["text"]
    assert "*AI Suggested Action:*" in slack_payload["text"]
    assert slack_payload["blocks"][0]["type"] == "section"


def test_api_exposes_anomaly_flags_and_incidents():
    user_id = create_user("api-owner")
    server_id = create_monitor(user_id, "edge-gateway")

    now = datetime.now(timezone.utc)
    db = SessionLocal()
    try:
        db.add(
            HealthCheck(
                server_id=server_id,
                status=1,
                timestamp=now.isoformat(),
                telemetry_json=json.dumps({"status_code": 200, "response_time_ms": 940.0}),
                is_anomaly=True,
                anomaly_score=-0.2145,
            )
        )
        db.add(
            Incident(
                server_id=server_id,
                user_id=user_id,
                hostname="edge-gateway",
                target_address="https://edge-gateway.example.com/health",
                status="RESOLVED",
                status_code=502,
                reason="Expected HTTP 200, got 502",
                started_at=(now - timedelta(minutes=10)).isoformat(),
                resolved_at=(now - timedelta(minutes=8)).isoformat(),
                ai_summary="Gateway returned HTTP 502 Bad Gateway.",
                ai_suggested_action="Inspect upstream worker health.",
            )
        )
        db.commit()
    finally:
        db.close()

    with TestClient(main.app, base_url="https://testserver") as client:
        login_res = client.post("/login", json={"username": "api-owner", "password": "Secure1!"})
        assert login_res.status_code == 200

        servers_res = client.get("/servers")
        assert servers_res.status_code == 200
        srv = servers_res.json()[0]
        assert srv["current_anomaly"] is True
        assert srv["recent_anomaly_count"] == 1
        assert srv["anomaly_alerts_enabled"] is True

        history_res = client.get(f"/servers/{server_id}/history")
        assert history_res.status_code == 200
        point = history_res.json()[0]
        assert point["is_anomaly"] is True
        assert point["anomaly_score"] == pytest.approx(-0.2145)

        incidents_res = client.get(f"/servers/{server_id}/incidents")
        assert incidents_res.status_code == 200
        inc = incidents_res.json()[0]
        assert inc["ai_summary"] == "Gateway returned HTTP 502 Bad Gateway."
        assert inc["ai_suggested_action"] == "Inspect upstream worker health."
