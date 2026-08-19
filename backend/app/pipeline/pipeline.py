from datetime import datetime, timezone
from ..core.config import settings
from .models import *
from .steps import *
from ..tracing.tracer import Tracer
from ..validators.validators import *
from ..observability.stats import confidence_is_healthy, finalize_trace

class Pipeline:
    def __init__(self, intake_step=None, extraction_step=None, classification_step=None, summarization_step=None, pipeline_version=None):
        self.intake=intake_step or IntakeStep(); self.extraction=extraction_step or GroqExtractionStep(); self.classification=classification_step or GroqClassificationStep(); self.summarization=summarization_step or GroqSummarizationStep(); self.version=pipeline_version or settings.pipeline_version
        self.last_trace: Trace | None = None
    def run(self, document: RawDocument) -> Trace:
        trace=Trace(document_id=document.document_id, started_at=now(), pipeline_version=self.version); tracer=Tracer(trace)
        self.last_trace = trace
        with tracer.span("intake",0,document) as s: normalized=self.intake.run(document); s.serialized_output=normalized.model_dump(mode="json")
        with tracer.span("extraction",1,normalized) as s:
            try: extracted=self.extraction.run(normalized)
            finally: _record_llm_call(s, self.extraction)
            s.serialized_output=extracted.model_dump(mode="json"); s.confidence=extracted.confidence; s.validation_results=extraction_grounding(normalized.normalized_text, extracted)+[currency_consistency(normalized.normalized_text,extracted)]
            if any(not x.passed for x in s.validation_results) or not confidence_is_healthy(s.confidence): s.status=SpanStatus.DEGRADED
        with tracer.span("classification",2,normalized) as s:
            try: classified=self.classification.run(normalized, extracted)
            finally: _record_llm_call(s, self.classification)
            s.serialized_output=classified.model_dump(mode="json"); s.confidence=classified.confidence; s.validation_results=[classification_confidence(classified, settings.classification_confidence_threshold)]
            if not s.validation_results[0].passed or not confidence_is_healthy(s.confidence): s.status=SpanStatus.DEGRADED
        with tracer.span("summarization",3,normalized) as s:
            try: summary=self.summarization.run(normalized,extracted,classified)
            finally: _record_llm_call(s, self.summarization)
            s.serialized_output=summary.model_dump(mode="json"); s.confidence=summary.confidence
        trace.final_output=summary; trace.ended_at=now()
        finalize_trace(trace)
        tracer.finish()
        return trace

def _record_llm_call(span: Span, step: object) -> None:
    response=getattr(step, "last_response", None)
    attempt=getattr(getattr(step, "llm", None), "last_attempt", None)
    if response is not None:
        attempt={"prompt":response.prompt,"raw_response":response.raw_response,"model_name":response.model_name,"input_tokens":response.input_tokens,"output_tokens":response.output_tokens,"total_tokens":response.total_tokens}
    if attempt is None: return
    span.provider="groq"; span.prompt=attempt.get("prompt"); span.raw_model_response=attempt.get("raw_response"); span.model_name=attempt.get("model_name")
    span.input_tokens=attempt.get("input_tokens"); span.output_tokens=attempt.get("output_tokens"); span.total_tokens=attempt.get("total_tokens")
