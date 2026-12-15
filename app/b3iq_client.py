from __future__ import annotations

import time
from typing import Any, Awaitable

import b3iq
from b3iq import AsyncB3IQ, RequestOptions

from .config import Settings

DEFAULT_MAX_RETRIES = 3


def _options(timeout_s: float, traceparent: str | None = None) -> RequestOptions:
    """The SDK options of one call: its timeout, and the trace of the request it serves when there is one."""
    options: RequestOptions = {"timeout": timeout_s}
    if traceparent:
        options["traceparent"] = traceparent
    return options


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
    """Inference, keyless action packs and Firecracker sandboxes, called through the `b3iq` SDK."""

    def __init__(self, settings: Settings, *, sdk: AsyncB3IQ | None = None) -> None:
        self.settings = settings
        # With no options the SDK finds its own way: inside the deployed service it calls the API with no key
        # (the service's `uses:` grant in b3iq.yaml decides what it may call), and on a developer's machine it
        # uses B3IQ_API_KEY.
        self._b3iq = sdk or AsyncB3IQ(max_retries=DEFAULT_MAX_RETRIES)

    async def aclose(self) -> None:
        await self._b3iq.aclose()

    @property
    def auth_mode(self) -> str:
        """How calls are authorized: `demo` makes none, `api-key` sends a developer's key and
        `sandbox-grant` relies on the service's grant."""
        if self.settings.demo_mode:
            return "demo"
        sends_key = bool(self._b3iq.api_key) and self._b3iq.routes["node_kind"] == "edge"
        return "api-key" if sends_key else "sandbox-grant"

    async def _call(self, endpoint: str, request: Awaitable[Any]) -> dict[str, Any]:
        """Await one SDK call. A failure is the app's own `B3IQError`, and an empty answer is an empty dict."""
        try:
            data = await request
        except b3iq.B3IQTimeoutError as exc:
            raise B3IQError(status=504, code="upstream_timeout", detail=exc.detail, endpoint=endpoint) from exc
        except b3iq.B3IQConnectionError as exc:
            raise B3IQError(status=502, code="upstream_unreachable", detail=exc.detail, endpoint=endpoint) from exc
        except b3iq.B3IQError as exc:
            status = exc.status or 502
            raise B3IQError(
                status=status,
                code=exc.code,
                detail=_format_error_detail(status, exc.code, exc.detail),
                endpoint=endpoint,
            ) from exc
        return dict(data) if isinstance(data, dict) else {}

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
        data = await self._call(
            "/v1/infer/chat/completions",
            self._b3iq.infer.create_chat_completion(payload, **_options(120.0, traceparent)),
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
        return await self._call(
            "/v1/actions/call",
            self._b3iq.actions.call(
                {"ref": _normalize_action_ref(ref), "input": input_data},
                **_options(timeout_s, traceparent),
            ),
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
        result = await self._call(
            "/v1/sandboxes",
            self._b3iq.sandboxes.create_sandbox(payload, **_options(60.0, traceparent)),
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
        return await self._call(
            f"/v1/sandboxes/{sandbox_id}/files",
            self._b3iq.sandboxes.write_file(
                sandbox_id, text, path=path, mkdir=True, **_options(45.0, traceparent)
            ),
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
        result = await self._call(
            f"/v1/sandboxes/{sandbox_id}/exec",
            self._b3iq.sandboxes.exec(
                sandbox_id, payload, **_options(float(timeout_ms / 1000.0 + 15.0), traceparent)
            ),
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
        return await self._call(
            f"/v1/sandboxes/{sandbox_id}/run_code",
            self._b3iq.sandboxes.run_code(
                sandbox_id, payload, **_options(float(timeout_ms / 1000.0 + 15.0), traceparent)
            ),
        )

    async def delete_sandbox(self, sandbox_id: str) -> None:
        await self._call(
            f"/v1/sandboxes/{sandbox_id}",
            self._b3iq.sandboxes.delete_sandbox(sandbox_id, **_options(15.0)),
        )
