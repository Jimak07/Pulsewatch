"""NVIDIA NIM AI Incident Triage & Root-Cause Summary service."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from typing import Any, Optional

import httpx

logger = logging.getLogger("pulsewatch.ai_triage")

DEFAULT_NIM_BASE_URL = "https://integrate.api.nvidia.com/v1"
DEFAULT_NIM_MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"
DEFAULT_TRIAGE_TIMEOUT_SECONDS = 8.0

SYSTEM_PROMPT = (
    "You are an SRE incident triage assistant for PulseWatch. "
    "Analyze ONLY the telemetry provided in the user message. "
    "Never invent logs, stack traces, hostnames, metrics, or infrastructure components that were not provided. "
    "Respond with strict JSON only—no markdown or extra text—matching this exact schema:\n"
    '{"root_cause": "<max 2 concise sentences>", "next_step": "<1 concrete first debugging step>"}'
)


def get_nvidia_api_key() -> Optional[str]:
    value = os.getenv("NVIDIA_API_KEY", "").strip()
    return value or None


def get_nim_base_url() -> str:
    return (os.getenv("NVIDIA_NIM_BASE_URL") or DEFAULT_NIM_BASE_URL).strip().rstrip("/")


def get_nim_model() -> str:
    return (os.getenv("NVIDIA_NIM_MODEL") or DEFAULT_NIM_MODEL).strip()


def get_triage_timeout_seconds() -> float:
    raw = os.getenv("AI_TRIAGE_TIMEOUT_SECONDS", str(DEFAULT_TRIAGE_TIMEOUT_SECONDS)).strip()
    try:
        return max(0.5, float(raw))
    except ValueError:
        return DEFAULT_TRIAGE_TIMEOUT_SECONDS


def _parse_triage_json(raw_content: str) -> tuple[Optional[str], Optional[str]]:
    text = (raw_content or "").strip()
    if not text:
        return None, None

    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()
    elif not text.startswith("{"):
        brace_match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if brace_match:
            text = brace_match.group(0).strip()

    try:
        parsed = json.loads(text)
    except ValueError:
        return None, None

    if not isinstance(parsed, dict):
        return None, None

    root_cause = parsed.get("root_cause")
    next_step = parsed.get("next_step")
    if not isinstance(root_cause, str) or not root_cause.strip():
        return None, None
    if not isinstance(next_step, str) or not next_step.strip():
        return None, None

    return root_cause.strip(), next_step.strip()


async def _call_nim_chat_completions(
    context: dict[str, Any],
    api_key: str,
    base_url: str,
    model: str,
    timeout_seconds: float,
    client: Optional[httpx.AsyncClient] = None,
) -> tuple[Optional[str], Optional[str]]:
    payload_context = {
        "monitor_name": context.get("hostname"),
        "target_url": context.get("target_address"),
        "monitor_type": context.get("monitor_type", "http"),
        "http_status_code": context.get("status_code"),
        "failure_reason": context.get("reason"),
        "recent_readings": context.get("recent_readings") or [],
        "concurrent_failures_last_60s": context.get("concurrent_failures") or {
            "count": 0,
            "monitors": [],
        },
    }

    body: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    "Triage this confirmed UP -> DOWN outage using only the telemetry below:\n"
                    f"{json.dumps(payload_context, default=str)}"
                ),
            },
        ],
        "temperature": 0.2,
        "max_tokens": 512,
    }
    if "nemotron" in model.lower():
        # Nemotron reasoning models spend max_tokens on thinking unless disabled,
        # which can leave message.content empty or exceed the 8s triage timeout.
        body["chat_template_kwargs"] = {"enable_thinking": False}
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    endpoint = f"{base_url}/chat/completions"

    owns_client = client is None
    active_client = client or httpx.AsyncClient(timeout=timeout_seconds)
    try:
        response = await active_client.post(endpoint, headers=headers, json=body, timeout=timeout_seconds)
        if response.status_code < 200 or response.status_code >= 300:
            logger.warning("NVIDIA NIM returned HTTP %s during incident triage", response.status_code)
            return None, None

        data = response.json()
        choices = data.get("choices") or []
        if not choices or not isinstance(choices[0], dict):
            return None, None
        message = choices[0].get("message") or {}
        content = message.get("content") or ""
        root_cause, next_step = _parse_triage_json(content)
        if root_cause is None:
            logger.warning("NVIDIA NIM returned unparseable triage payload")
        return root_cause, next_step
    finally:
        if owns_client:
            await active_client.aclose()


async def triage_incident(
    context: dict[str, Any],
    client: Optional[httpx.AsyncClient] = None,
) -> tuple[Optional[str], Optional[str]]:
    """Generate `(ai_summary, ai_suggested_action)` via NVIDIA NIM, failing safe to `(None, None)`."""
    api_key = get_nvidia_api_key()
    if not api_key:
        return None, None

    base_url = get_nim_base_url()
    model = get_nim_model()
    timeout_seconds = get_triage_timeout_seconds()

    try:
        return await asyncio.wait_for(
            _call_nim_chat_completions(
                context=context,
                api_key=api_key,
                base_url=base_url,
                model=model,
                timeout_seconds=timeout_seconds,
                client=client,
            ),
            timeout=timeout_seconds,
        )
    except asyncio.TimeoutError:
        logger.warning("NVIDIA NIM triage timed out after %.1fs", timeout_seconds)
        return None, None
    except Exception as exc:
        logger.warning("NVIDIA NIM triage failed gracefully: %s", exc)
        return None, None
