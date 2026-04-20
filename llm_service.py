from __future__ import annotations

import json
from dataclasses import dataclass
from time import monotonic
from typing import Any
from urllib import error, request

from config import load_settings


API_URL = "https://api.openai.com/v1/responses"
JSON_RESPONSE_FORMAT = {
    "format": {
        "type": "json_object",
    }
}
HEALTH_CACHE_SECONDS = 60.0


@dataclass(frozen=True)
class LlmResult:
    ok: bool
    payload: dict[str, Any]
    provider: str
    error: str | None = None


@dataclass(frozen=True)
class LlmHealth:
    configured: bool
    ready: bool
    provider: str
    model: str
    error: str | None = None


class LlmRequestError(Exception):
    def __init__(self, code: str, message: str | None = None) -> None:
        super().__init__(message or code)
        self.code = code
        self.message = message or code


class LlmService:
    def __init__(self) -> None:
        settings = load_settings()
        self.api_key = settings.openai_api_key
        self.model = settings.openai_model
        self._health_cache: LlmHealth | None = None
        self._health_checked_at = 0.0

    def configured(self) -> bool:
        return bool(self.api_key)

    def available(self) -> bool:
        return self.configured()

    def _extract_output_text(self, payload: dict[str, Any]) -> str:
        text_parts: list[str] = []
        if isinstance(payload.get("output_text"), str):
            text_parts.append(payload["output_text"])
        for item in payload.get("output", []):
            for content in item.get("content", []):
                if content.get("type") == "output_text":
                    text_parts.append(content.get("text", ""))
        return "\n".join(part for part in text_parts if part).strip()

    def _strip_code_fence(self, text: str) -> str:
        cleaned = text.strip()
        if not cleaned.startswith("```"):
            return cleaned

        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        return "\n".join(lines).strip()

    def _extract_json_text(self, text: str) -> str:
        cleaned = self._strip_code_fence(text)
        if cleaned.startswith("{") and cleaned.endswith("}"):
            return cleaned

        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and start < end:
            return cleaned[start : end + 1]
        raise ValueError("missing_json_object")

    def _parse_error(self, exc: error.HTTPError) -> LlmRequestError:
        try:
            body = exc.read().decode("utf-8")
            payload = json.loads(body)
            details = payload.get("error", {})
            code = str(details.get("code") or details.get("type") or f"http_{exc.code}")
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
            return LlmRequestError(f"http_{exc.code}", exc.reason)

        # Avoid echoing any sensitive-looking key fragments back into the UI.
        if code == "invalid_api_key":
            return LlmRequestError(code, "invalid_api_key")

        message = str(details.get("message") or exc.reason or code)
        return LlmRequestError(code, message)

    def _request_json(self, prompt: str) -> dict[str, Any]:
        body = json.dumps(
            {
                "model": self.model,
                "input": prompt,
                "text": JSON_RESPONSE_FORMAT,
            }
        ).encode("utf-8")
        req = request.Request(
            API_URL,
            data=body,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=30) as response:
                raw = response.read().decode("utf-8")
        except error.HTTPError as exc:
            raise self._parse_error(exc) from exc
        except error.URLError as exc:
            raise LlmRequestError("network_error", str(exc.reason)) from exc

        response_payload = json.loads(raw)
        text = self._extract_output_text(response_payload)
        json_text = self._extract_json_text(text)
        return json.loads(json_text)

    def generate(self, prompt: str) -> LlmResult:
        if not self.configured():
            return LlmResult(ok=False, payload={}, provider="template", error="missing_api_key")
        try:
            payload = self._request_json(prompt)
            return LlmResult(ok=True, payload=payload, provider="openai", error=None)
        except LlmRequestError as exc:
            return LlmResult(ok=False, payload={}, provider="template", error=exc.code)
        except (TimeoutError, json.JSONDecodeError, KeyError, ValueError):
            return LlmResult(ok=False, payload={}, provider="template", error="invalid_json_output")

    def health(self, force: bool = False) -> LlmHealth:
        if not self.configured():
            return LlmHealth(
                configured=False,
                ready=False,
                provider="template",
                model=self.model,
                error="missing_api_key",
            )

        now = monotonic()
        if not force and self._health_cache and now - self._health_checked_at < HEALTH_CACHE_SECONDS:
            return self._health_cache

        probe = self.generate('Return a JSON object with {"ok": true}.')
        health = LlmHealth(
            configured=True,
            ready=probe.ok,
            provider=probe.provider,
            model=self.model,
            error=probe.error,
        )
        self._health_cache = health
        self._health_checked_at = now
        return health
