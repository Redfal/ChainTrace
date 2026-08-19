from .models import *
from ..pipeline.models import Trace
from ..pipeline.models import FailureDiagnosis
from ..observability.stats import finalize_trace
def index_trace(trace: Trace):
    finalize_trace(trace)
    with SessionLocal.begin() as db:
        summary=trace.summary
        db.merge(TraceRecord(trace_id=str(trace.trace_id),document_id=str(trace.document_id),started_at=trace.started_at.replace(tzinfo=None),status=trace.status.value,pipeline_version=trace.pipeline_version,span_count=len(trace.spans),document_type=summary.document_type.value if summary and summary.document_type else None,total_latency_ms=summary.total_latency_ms if summary else 0,average_confidence=summary.average_confidence if summary else None,failed_step_count=summary.failed_step_count if summary else 0,degraded_step_count=summary.degraded_step_count if summary else 0))
        for s in trace.spans: db.merge(SpanRecord(span_id=str(s.span_id),trace_id=str(s.trace_id),step_name=s.step_name,step_index=s.step_index,status=s.status.value,confidence=s.confidence,latency_ms=s.latency_ms,payload={"validation_results":[x.model_dump(mode="json") for x in s.validation_results]}))

def index_diagnosis(diagnosis: FailureDiagnosis):
    with SessionLocal.begin() as db:
        db.merge(DiagnosisRecord(diagnosis_id=str(diagnosis.diagnosis_id),trace_id=str(diagnosis.trace_id),root_cause_step=diagnosis.root_cause_step,failure_category=diagnosis.failure_category.value,diagnosis_confidence=diagnosis.diagnosis_confidence,diagnosed_at=diagnosis.created_at.replace(tzinfo=None)))
