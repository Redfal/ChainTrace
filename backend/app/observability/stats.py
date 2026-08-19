from ..pipeline.models import DocumentType, Span, SpanStatus, Trace, TraceStatus, TraceSummary
from ..core.config import settings

def confidence_is_healthy(confidence: float | None) -> bool:
    """Central confidence policy; low confidence degrades but never fails a span."""
    return confidence is None or confidence >= settings.confidence_degraded_threshold

def derive_trace_status(spans: list[Span]) -> TraceStatus:
    if any(span.status == SpanStatus.FAILURE for span in spans): return TraceStatus.FAILURE
    if any(span.status in (SpanStatus.DEGRADED, SpanStatus.WARNING) for span in spans): return TraceStatus.DEGRADED
    return TraceStatus.SUCCESS

def build_trace_summary(trace: Trace) -> TraceSummary:
    confidences=[span.confidence for span in trace.spans if span.confidence is not None]
    classification=next((span for span in trace.spans if span.step_name == "classification"), None)
    document_type=None
    if classification and isinstance(classification.serialized_output, dict):
        raw_type=classification.serialized_output.get("document_type")
        if raw_type:
            try: document_type=DocumentType(raw_type)
            except ValueError: document_type=None
    return TraceSummary(
        trace_id=trace.trace_id, created_at=trace.started_at, status=trace.status, document_type=document_type,
        total_latency_ms=round(sum(span.latency_ms or 0 for span in trace.spans), 2), span_count=len(trace.spans),
        failed_step_count=sum(span.status == SpanStatus.FAILURE for span in trace.spans),
        degraded_step_count=sum(span.status in (SpanStatus.DEGRADED, SpanStatus.WARNING) for span in trace.spans),
        average_confidence=round(sum(confidences) / len(confidences), 4) if confidences else None,
    )

def finalize_trace(trace: Trace) -> Trace:
    trace.status=derive_trace_status(trace.spans)
    trace.summary=build_trace_summary(trace)
    return trace
