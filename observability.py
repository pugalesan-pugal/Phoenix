"""
Generic Phoenix observability helpers for Python agents and applications.

Install: pip install -r requirements.txt
Start Phoenix separately: phoenix serve

Configure:
    PHOENIX_COLLECTOR_ENDPOINT=http://localhost:6006
    PHOENIX_PROJECT=my-agent
    ENABLE_TRACING=true
    ENABLE_AUTO_INSTRUMENTATION=false

Important: Phoenix is a separate service. OpenTelemetry has one global
tracer provider per Python process, so configure one Phoenix project per
process rather than one project per logger instance.
"""
from __future__ import annotations

import json
import logging
import os
import re
from contextlib import contextmanager
from typing import Any, Iterator, Mapping, Optional

from opentelemetry import trace
from opentelemetry.trace import Span, Status, StatusCode

logger = logging.getLogger(__name__)

_SENSITIVE_KEY_PARTS = (
    "password", "passwd", "secret", "token", "api_key", "apikey",
    "authorization", "cookie", "credential", "private_key",
)


def _enabled(value: Optional[str], default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _redact(value: Any, max_length: int = 2000) -> Any:
    """Make data JSON-safe and redact common secret-bearing dictionary keys."""
    if isinstance(value, Mapping):
        result = {}
        for key, item in value.items():
            key_text = str(key)
            normalized = re.sub(r"[-\s]", "_", key_text.lower())
            if any(part in normalized for part in _SENSITIVE_KEY_PARTS):
                result[key_text] = "[REDACTED]"
            else:
                result[key_text] = _redact(item, max_length)
        return result
    if isinstance(value, (list, tuple)):
        return [_redact(item, max_length) for item in value]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    text = str(value)
    return text if len(text) <= max_length else text[:max_length] + "...[truncated]"


def _safe_json(value: Any, max_length: int = 2000) -> str:
    try:
        return json.dumps(_redact(value, max_length), ensure_ascii=False, default=str)[:max_length]
    except Exception:
        return '"[unserializable]"'


class PhoenixLogger:
    """Reusable tracing wrapper for AI agents and general Python applications."""

    def __init__(
        self,
        app_name: Optional[str] = None,
        endpoint: Optional[str] = None,
        enabled: Optional[bool] = None,
        auto_instrument: Optional[bool] = None,
    ) -> None:
        self.app_name = (
            app_name
            or os.getenv("PHOENIX_PROJECT")
            or os.getenv("PHOENIX_PROJECT_NAME")
            or "python-agent"
        )
        self.endpoint = endpoint or os.getenv(
            "PHOENIX_COLLECTOR_ENDPOINT", "http://localhost:6006"
        )
        self.enabled = enabled if enabled is not None else _enabled(
            os.getenv("ENABLE_TRACING"), True
        )
        self.auto_instrument = (
            auto_instrument if auto_instrument is not None
            else _enabled(os.getenv("ENABLE_AUTO_INSTRUMENTATION"), False)
        )
        self.provider = None
        self.tracer = trace.get_tracer(self.app_name)

        if self.enabled:
            self._initialize()

    def _initialize(self) -> None:
        """Configure the process-wide Phoenix exporter; do not start Phoenix."""
        try:
            from phoenix.otel import register

            self.provider = register(
                project_name=self.app_name,
                endpoint=self.endpoint,
                auto_instrument=self.auto_instrument,
                batch=True,
            )
            self.tracer = trace.get_tracer(self.app_name)
            logger.info("Phoenix tracing configured for %s", self.app_name)
        except Exception:
            logger.exception("Phoenix initialization failed; continuing without export")
            self.enabled = False
            self.tracer = trace.get_tracer(self.app_name)

    @contextmanager
    def trace_operation(
        self,
        operation_name: str,
        *,
        inputs: Any = None,
        attributes: Optional[Mapping[str, Any]] = None,
    ) -> Iterator[Span]:
        """Create a span around an operation; nested calls create child spans."""
        with self.tracer.start_as_current_span(operation_name) as span:
            span.set_attribute("app.name", self.app_name)
            if inputs is not None:
                span.set_attribute("input.value", _safe_json(inputs))
            if attributes:
                self.add_attributes(span, attributes)
            try:
                yield span
            except Exception as exc:
                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, str(exc)[:500]))
                raise

    def log_event(
        self, event_name: str, *, attributes: Optional[Mapping[str, Any]] = None
    ) -> None:
        """Record a simple event as a span."""
        with self.trace_operation(event_name, attributes=attributes):
            pass

    def record_error(
        self, error: BaseException, *, operation: str = "agent.error"
    ) -> None:
        """Record an exception in its own error span."""
        with self.tracer.start_as_current_span(operation) as span:
            span.set_attribute("app.name", self.app_name)
            span.record_exception(error)
            span.set_status(Status(StatusCode.ERROR, str(error)[:500]))

    def add_attributes(self, span: Span, attributes: Mapping[str, Any]) -> None:
        """Attach safe custom attributes to an existing span."""
        for key, value in attributes.items():
            if value is None:
                continue
            if isinstance(value, (str, bool, int, float)):
                span.set_attribute(str(key), value)
            else:
                span.set_attribute(str(key), _safe_json(value))

    def shutdown(self) -> None:
        """Flush and shut down the provider at process exit."""
        if self.provider is None:
            return
        try:
            self.provider.force_flush()
        except Exception:
            logger.exception("Phoenix force_flush failed")
        try:
            self.provider.shutdown()
        except Exception:
            logger.exception("Phoenix provider shutdown failed")


def init_observability(
    app_name: Optional[str] = None,
    *,
    endpoint: Optional[str] = None,
    enabled: Optional[bool] = None,
    auto_instrument: Optional[bool] = None,
) -> PhoenixLogger:
    """Convenience factory for application startup."""
    return PhoenixLogger(
        app_name=app_name,
        endpoint=endpoint,
        enabled=enabled,
        auto_instrument=auto_instrument,
    )
