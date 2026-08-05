"""OpenTelemetry setup for Granveo services.

Per architecture section 13.3:
- Trace: Host request -> MCP edge -> auth -> domain -> retrieval/workflow -> provider,
  using propagated trace context (W3C).
- MCP 2026 documents standard trace context and deprecates protocol logging [S2].
"""

from __future__ import annotations

import os
from typing import Any

from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter


def setup_tracing(
    service_name: str = "granveo",
    otlp_endpoint: str | None = None,
    console: bool = False,
) -> TracerProvider:
    """Set up OpenTelemetry tracing with W3C trace context propagation."""
    resource = Resource.create(
        {
            "service.name": service_name,
        }
    )

    provider = TracerProvider(resource=resource)

    if otlp_endpoint or os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
        endpoint = otlp_endpoint or os.environ["OTEL_EXPORTER_OTLP_ENDPOINT"]
        provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint}/v1/traces"))
        )

    if console:
        provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))

    trace.set_tracer_provider(provider)
    return provider


def setup_metrics(service_name: str = "granveo") -> MeterProvider:
    """Set up OpenTelemetry metrics with an in-memory reader for development."""
    resource = Resource.create({"service.name": service_name})
    reader = InMemoryMetricReader()
    provider = MeterProvider(resource=resource, metric_readers=[reader])
    metrics.set_meter_provider(provider)
    return provider


def get_tracer(name: str = "granveo"):
    """Get a tracer instance."""
    return trace.get_tracer(name)


def get_meter(name: str = "granveo"):
    """Get a meter instance."""
    return metrics.get_meter(name)


def create_span(name: str, attributes: dict[str, Any] | None = None):
    """Create a traced span with optional attributes."""
    tracer = get_tracer()
    return tracer.start_as_current_span(name, attributes=attributes)


__all__ = [
    "setup_tracing",
    "setup_metrics",
    "get_tracer",
    "get_meter",
    "create_span",
]
