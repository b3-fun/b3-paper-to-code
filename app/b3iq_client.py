from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlencode

import httpx

from .config import Settings

logger = logging.getLogger(__name__)

_TRANSIENT_RETRY_STATUSES = {429, 503}
_DEFAULT_RETRY_DELAYS = (1.5, 3.0, 5.0)
_MAX_RETRY_AFTER_S = 6.0


def _parse_retry_after(raw: str | None) -> float | None:
    if not raw:
        return None
    val = raw.strip()
    if not val:
        return None
    try:
        secs = float(val)
        return min(_MAX_RETRY_AFTER_S, max(0.0, secs))
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(val)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        delta = (dt - datetime.now(timezone.utc)).total_seconds()
        return min(_MAX_RETRY_AFTER_S, max(0.0, delta))
    except Exception:
        return None


def _format_error_detail(status: int, code: str, detail: str) -> str:
    low_code = code.lower()
    low_detail = detail.lower()
    if status == 429 and ("concurrency" in low_code or "concurrency" in low_detail):
        return (
            f"Sandbox concurrency limit reached ({detail}). "
            "Wait for an active run to finish and retry."
        )
    if status == 429 and "rate" in low_code:
        return f"B3IQ rate limit reached ({detail}). Please retry in a few seconds."
    if status == 503 and ("node_unavailable" in low_code or "unavailable" in low_code):
        return f"B3IQ compute node temporarily unavailable ({detail}). Please retry shortly."
    return detail


class B3IQError(Exception):
    """Structured error raised when an upstream B3IQ API request fails."""

    def __init__(
        self,
        *,
        status: int,
        code: str,
        detail: str,
        endpoint: str,
    ) -> None:
        super().__init__(f"{code} ({status}) on {endpoint}: {detail}")
        self.status = status
        self.code = code
        self.detail = detail
        self.endpoint = endpoint

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "code": self.code,
            "detail": self.detail,
            "endpoint": self.endpoint,
        }


def _normalize_action_ref(ref: str) -> str:
    """Ensure action refs carry a major version pin per OpenAPI ActionRef schema."""
    cleaned = ref.strip()
    if "@" not in cleaned:
        return f"{cleaned}@1"
    return cleaned


class B3IQClient:
    """Async client for B3IQ inference, keyless action packs, and Firecracker sandboxes."""

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        retry_delays: tuple[float, ...] = _DEFAULT_RETRY_DELAYS,
    ) -> None:
        self.settings = settings
        self.base_url = settings.b3iq_api_url
        self._retry_delays = tuple(retry_delays)
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            transport=transport,
            timeout=httpx.Timeout(connect=10.0, read=120.0, write=30.0, pool=10.0),
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    def _headers(
        self,
        *,
        for_infer: bool = False,
        content_type: str | None = "application/json",
        traceparent: str | None = None,
    ) -> dict[str, str]:
        headers: dict[str, str] = {}
        if content_type:
            headers["content-type"] = content_type
        key = self.settings.b3iq_api_key
        if key and key != "in-sandbox":
            headers["authorization"] = f"Bearer {key}"
        elif for_infer:
            headers["authorization"] = "Bearer in-sandbox"
        elif key == "in-sandbox":
            logger.debug("Omitting placeholder 'in-sandbox' Authorization header for non-infer endpoint")
        if traceparent:
            headers["traceparent"] = traceparent
        return headers

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: Any = None,
        content: bytes | str | None = None,
        content_type: str | None = "application/json",
        for_infer: bool = False,
        timeout_s: float = 65.0,
        traceparent: str | None = None,
    ) -> dict[str, Any]:
        headers = self._headers(
            for_infer=for_infer,
            content_type=content_type if (json_body is not None or content is not None) else None,
            traceparent=traceparent,
        )
        max_retries = len(self._retry_delays)
        resp: httpx.Response | None = None
        for attempt in range(max_retries + 1):
            try:
                if content is not None:
                    resp = await self._client.request(
                        method,
                        path,
                        content=content,
                        headers=headers,
                        timeout=timeout_s,
                    )
                elif json_body is not None:
                    resp = await self._client.request(
                        method,
                        path,
                        json=json_body,
                        headers=headers,
                        timeout=timeout_s,
                    )
                else:
                    resp = await self._client.request(
                        method,
                        path,
                        headers=headers,
                        timeout=timeout_s,
                    )
            except httpx.TimeoutException as exc:
                raise B3IQError(
                    status=504,
                    code="upstream_timeout",
                    detail=f"Request to B3IQ timed out after {timeout_s:.0f}s",
                    endpoint=path,
                ) from exc
            except httpx.HTTPError as exc:
                raise B3IQError(
                    status=502,
                    code="upstream_unreachable",
                    detail=f"Could not reach B3IQ gateway at {self.base_url}: {exc}",
                    endpoint=path,
                ) from exc

            if resp.status_code in _TRANSIENT_RETRY_STATUSES and attempt < max_retries:
                retry_after = _parse_retry_after(resp.headers.get("retry-after"))
                delay = retry_after if retry_after is not None else self._retry_delays[attempt]
                if delay > 0:
                    await asyncio.sleep(delay)
                continue
            break

        assert resp is not None

        if resp.status_code == 204 or not resp.content:
            if resp.is_success:
                return {}
            code = f"http_{resp.status_code}"
            detail = _format_error_detail(
                resp.status_code,
                code,
                resp.reason_phrase or "Upstream error",
            )
            raise B3IQError(
                status=resp.status_code,
                code=code,
                detail=detail,
                endpoint=path,
            )

        try:
            data = resp.json()
        except ValueError:
            data = {"detail": resp.text[:400]}

        if not resp.is_success:
            err = data.get("error") if isinstance(data, dict) else None
            if isinstance(err, dict):
                code = str(err.get("code") or err.get("type") or f"http_{resp.status_code}")
                detail = str(err.get("message") or err.get("detail") or resp.reason_phrase)
            elif isinstance(data, dict):
                code = str(data.get("code") or f"http_{resp.status_code}")
                detail = str(data.get("detail") or data.get("message") or resp.reason_phrase)
            else:
                code = f"http_{resp.status_code}"
                detail = str(data)[:300]
            raise B3IQError(
                status=resp.status_code,
                code=code,
                detail=_format_error_detail(resp.status_code, code, detail),
                endpoint=path,
            )

        return data if isinstance(data, dict) else {"data": data}

    async def chat_completion(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 4096,
        traceparent: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": model or self.settings.b3iq_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        data = await self._request(
            "POST",
            "/v1/infer/chat/completions",
            json_body=payload,
            for_infer=True,
            timeout_s=120.0,
            traceparent=traceparent,
        )
        choices = data.get("choices") or []
        content = ""
        if choices and isinstance(choices[0], dict):
            msg = choices[0].get("message") or {}
            content = str(msg.get("content") or "")
        return {
            "content": content,
            "model": data.get("model") or payload["model"],
            "usage": data.get("usage") or {},
        }

    async def call_action(
        self,
        ref: str,
        input_data: dict[str, Any],
        *,
        timeout_s: float = 45.0,
        traceparent: str | None = None,
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/v1/actions/call",
            json_body={"ref": _normalize_action_ref(ref), "input": input_data},
            timeout_s=timeout_s,
            traceparent=traceparent,
        )

    async def arxiv_search(
        self,
        query: str,
        *,
        max_results: int = 8,
        sort_by: str = "relevance",
        traceparent: str | None = None,
    ) -> dict[str, Any]:
        return await self.call_action(
            "io.b3os/arxiv/search@1",
            {
                "query": query[:500],
                "max_results": max(1, min(25, int(max_results))),
                "sort_by": sort_by,
            },
            traceparent=traceparent,
        )

    async def arxiv_get_papers(
        self,
        ids: list[str],
        *,
        traceparent: str | None = None,
    ) -> dict[str, Any]:
        return await self.call_action(
            "io.b3os/arxiv/get-papers@1",
            {"ids": ids[:20]},
            traceparent=traceparent,
        )

    async def wikipedia_search(
        self,
        query: str,
        *,
        limit: int = 3,
        traceparent: str | None = None,
    ) -> dict[str, Any]:
        return await self.call_action(
            "io.b3os/wikipedia/search@1",
            {"query": query[:300], "limit": max(1, min(10, int(limit)))},
            traceparent=traceparent,
        )

    async def wikipedia_get_summary(
        self,
        title: str,
        *,
        traceparent: str | None = None,
    ) -> dict[str, Any]:
        return await self.call_action(
            "io.b3os/wikipedia/get-summary@1",
            {"title": title[:255]},
            traceparent=traceparent,
        )

    async def create_runner_sandbox(
        self,
        *,
        vcpu: int = 1,
        memory_mib: int = 1024,
        timeout_s: int = 120,
        metadata: dict[str, str] | None = None,
        traceparent: str | None = None,
    ) -> dict[str, Any]:
        """Spawn an isolated code-interpreter sandbox: egress deny, zero secrets, zero API grant."""
        tags: dict[str, str] = {
            "b3iq.item": "sandbox/runner",
            "b3iq.app": self.settings.app_name,
        }
        if self.settings.b3iq_sandbox_id:
            tags["head"] = self.settings.b3iq_sandbox_id
        if metadata:
            for k, v in metadata.items():
                tags[str(k)[:40]] = str(v)[:120]
        payload: dict[str, Any] = {
            "template": "code-interpreter",
            "vcpu": vcpu,
            "memory_mib": memory_mib,
            "timeout_s": max(10, min(600, timeout_s)),
            "on_idle": "stop",
            "egress": {"mode": "deny"},
            "metadata": tags,
        }
        started = time.perf_counter()
        result = await self._request(
            "POST",
            "/v1/sandboxes",
            json_body=payload,
            timeout_s=60.0,
            traceparent=traceparent,
        )
        wall_ms = (time.perf_counter() - started) * 1000.0
        result.setdefault("_wall_ms", round(wall_ms, 2))
        return result

    async def write_sandbox_file(
        self,
        sandbox_id: str,
        path: str,
        text: str,
        *,
        traceparent: str | None = None,
    ) -> dict[str, Any]:
        qs = urlencode({"path": path, "mkdir": "1"})
        return await self._request(
            "PUT",
            f"/v1/sandboxes/{sandbox_id}/files?{qs}",
            content=text.encode("utf-8"),
            content_type="application/octet-stream",
            timeout_s=45.0,
            traceparent=traceparent,
        )

    async def exec_sandbox(
        self,
        sandbox_id: str,
        cmd: list[str] | str,
        *,
        cwd: str = "/workspace",
        env: dict[str, str] | None = None,
        stdin: str | None = None,
        timeout_ms: int = 30000,
        traceparent: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "cmd": cmd,
            "cwd": cwd,
            "timeout_ms": max(1000, min(60000, timeout_ms)),
        }
        if env:
            payload["env"] = env
        if stdin is not None:
            payload["stdin"] = stdin
        started = time.perf_counter()
        result = await self._request(
            "POST",
            f"/v1/sandboxes/{sandbox_id}/exec",
            json_body=payload,
            timeout_s=float(timeout_ms / 1000.0 + 15.0),
            traceparent=traceparent,
        )
        wall_ms = (time.perf_counter() - started) * 1000.0
        result.setdefault("_wall_ms", round(wall_ms, 2))
        return result

    async def run_sandbox_code(
        self,
        sandbox_id: str,
        code: str,
        *,
        language: str = "python",
        timeout_ms: int = 30000,
        env: dict[str, str] | None = None,
        traceparent: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "code": code,
            "language": language,
            "timeout_ms": max(1000, min(60000, timeout_ms)),
        }
        if env:
            payload["env"] = env
        return await self._request(
            "POST",
            f"/v1/sandboxes/{sandbox_id}/run_code",
            json_body=payload,
            timeout_s=float(timeout_ms / 1000.0 + 15.0),
            traceparent=traceparent,
        )

    async def delete_sandbox(self, sandbox_id: str) -> None:
        await self._request(
            "DELETE",
            f"/v1/sandboxes/{sandbox_id}",
            timeout_s=15.0,
        )
