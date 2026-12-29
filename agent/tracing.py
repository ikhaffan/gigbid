"""E3: one trace id from UI request to audit log. Spans go to any OTLP backend (Phoenix in docker compose) when
OTEL_EXPORTER_OTLP_ENDPOINT is set; the same events are always kept in `run_events` for the run viewer."""
import json
import os
from contextlib import nullcontext
from functools import lru_cache

from agent.guardrails import mask


@lru_cache
def _tracer():
    if not os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
        return None
    from opentelemetry import trace
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    p = TracerProvider(resource=Resource.create({"service.name": "gigbid"}))
    p.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(p)
    return trace.get_tracer("gigbid")


def span(name: str, trace_id: str, **attrs):
    t = _tracer()
    return t.start_as_current_span(name, attributes={"gigbid.trace_id": trace_id, **mask(attrs)}) if t else nullcontext()


def event(node: str, trace_id: str, data: dict) -> None:
    with span(node, trace_id, tokens=data.get("tokens", 0), cost_usd=data.get("cost_usd", 0.0), data=json.dumps(mask(data), default=str)[:4000]):
        pass
