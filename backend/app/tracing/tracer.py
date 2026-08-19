import time
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID
from ..pipeline.models import *
try:
    from opentelemetry import trace as otel_trace
except ImportError: otel_trace = None

class Tracer:
    def __init__(self, trace: Trace):
        self.trace=trace; self._otel=otel_trace.get_tracer("ai-failure-forensics") if otel_trace else None; self._root_token=None; self._root_span=None
        if self._otel:
            self._root_token=self._otel.start_as_current_span("pipeline", attributes={"ai.trace_id":str(trace.trace_id)})
            self._root_span=self._root_token.__enter__()

    def finish(self):
        if self._root_token:
            self._root_token.__exit__(None, None, None); self._root_token=None
    @contextmanager
    def span(self, step_name: str, step_index: int, input_value: Any):
        started=now(); span=Span(trace_id=self.trace.trace_id, step_name=step_name, step_index=step_index, started_at=started, serialized_input=input_value.model_dump(mode="json") if hasattr(input_value,"model_dump") else input_value)
        self.trace.spans.append(span); token=self._otel.start_as_current_span(step_name, attributes={"ai.trace_id":str(self.trace.trace_id),"ai.step_name":step_name}) if self._otel else None
        otel_span=token.__enter__() if token else None
        try:
            yield span
        except Exception as exc:
            span.status=SpanStatus.FAILURE; span.error_type=type(exc).__name__; span.error_message=str(exc); self.trace.error=str(exc); self.trace.ended_at=now()
            from ..observability.stats import finalize_trace
            finalize_trace(self.trace)
            self.finish()
            raise
        finally:
            span.ended_at=now(); span.latency_ms=(span.ended_at-span.started_at).total_seconds()*1000
            if otel_span: token.__exit__(None,None,None)
