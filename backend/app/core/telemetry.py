"""OpenTelemetry-ready tracing setup."""

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider


def init_telemetry(service_name: str, otlp_endpoint: str = "") -> trace.Tracer:
    """Initialize OpenTelemetry tracer provider and return service tracer."""
    resource = Resource.create({"service.name": service_name})
    provider = TracerProvider(resource=resource)
    trace.set_tracer_provider(provider)
    return trace.get_tracer(service_name)
