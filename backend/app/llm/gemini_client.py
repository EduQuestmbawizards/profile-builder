import json
import logging
from typing import Any

import httpx

from app.config import Settings
from app.llm.dev_recorder import record_or_replay

logger = logging.getLogger("pb.llm")


class LLMError(Exception):
    """Raised when an LLM call fails, times out, or returns invalid output."""


def _call_openai_json(
    *,
    system_prompt: str,
    user_payload: dict[str, Any],
    settings: Settings,
    timeout_override: float | None = None,
) -> dict[str, Any]:
    if not settings.openai_api_key:
        raise LLMError("OPENAI_API_KEY is not configured")

    req_timeout = float(timeout_override if timeout_override is not None else settings.llm_timeout_seconds)
    url = "https://api.openai.com/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.openai_api_key}",
        "Content-Type": "application/json",
    }
    body = {
        "model": settings.openai_model,
        "temperature": 0.3,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
        ],
    }

    try:
        res = httpx.post(url, headers=headers, json=body, timeout=req_timeout)
        status_code = getattr(res, "status_code", 200)
        if status_code == 400:
            err_msg = ""
            try:
                err_msg = str((res.json().get("error") or {}).get("message") or "")
            except Exception:
                pass
            if "temperature" in err_msg.lower():
                body_no_temp = {k: v for k, v in body.items() if k != "temperature"}
                res = httpx.post(url, headers=headers, json=body_no_temp, timeout=req_timeout)
                status_code = getattr(res, "status_code", 200)
        if status_code >= 400:
            err_msg = ""
            try:
                err_msg = str((res.json().get("error") or {}).get("message") or "")
            except Exception:
                pass
            logger.error("OpenAI HTTP %s: %s", status_code, err_msg or "bad request")
        res.raise_for_status()
        data = res.json()
        text = data["choices"][0]["message"]["content"]
        parsed = json.loads(text)
        if not isinstance(parsed, dict):
            raise LLMError("LLM did not return a JSON object")
        return parsed
    except httpx.TimeoutException as exc:
        logger.warning("OpenAI request timed out after %ss", settings.llm_timeout_seconds)
        raise LLMError("LLM request timed out") from exc
    except Exception as exc:
        logger.exception("OpenAI request failed")
        raise LLMError("LLM request failed") from exc


def call_gemini_json(
    *,
    system_prompt: str,
    user_payload: dict[str, Any],
    settings: Settings,
    timeout_override: float | None = None,
) -> dict[str, Any]:
    """Call configured LLM provider (gemini or openai) and parse a JSON object response."""
    provider = settings.llm_provider.strip().lower()
    if provider not in ("openai", "gemini"):
        raise LLMError(f"Unsupported LLM provider: {settings.llm_provider}")

    model_name = settings.openai_model.strip() if provider == "openai" else settings.gemini_model.strip()
    if not model_name:
        raise LLMError("LLM model name is not configured in env")
    request_spec = {
        "provider": provider,
        "model": model_name,
        "system_prompt": system_prompt,
        "user_payload": user_payload,
    }

    def _live() -> dict[str, Any]:
        if provider == "openai":
            return _call_openai_json(
                system_prompt=system_prompt,
                user_payload=user_payload,
                settings=settings,
                timeout_override=timeout_override,
            )
        if not settings.gemini_api_key:
            raise LLMError("GEMINI_API_KEY is not configured")

        req_timeout = float(timeout_override if timeout_override is not None else settings.llm_timeout_seconds)
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{settings.gemini_model}:generateContent?key={settings.gemini_api_key}"
        )

        body = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": json.dumps(user_payload, ensure_ascii=False)}],
                }
            ],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.3,
            },
        }

        try:
            res = httpx.post(url, json=body, timeout=req_timeout)
            res.raise_for_status()
            data = res.json()
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            parsed = json.loads(text)
            if not isinstance(parsed, dict):
                raise LLMError("LLM did not return a JSON object")
            return parsed
        except httpx.TimeoutException as exc:
            logger.warning("Gemini request timed out after %ss", settings.llm_timeout_seconds)
            raise LLMError("LLM request timed out") from exc
        except Exception as exc:
            logger.exception("Gemini request failed")
            raise LLMError("LLM request failed") from exc

    return record_or_replay(
        kind="llm",
        request_spec=request_spec,
        settings=settings,
        live_fn=_live,
        on_missing_error=LLMError,
    )
