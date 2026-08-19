from typing import Any
from ..pipeline.models import *
from ..storage.evals import EvalCaseRepository

def resolve_effective_diagnosis(diagnosis: FailureDiagnosis, feedback: Feedback) -> tuple[str | None, FailureType | None]:
    return (feedback.selected_root_cause_step or diagnosis.root_cause_step, feedback.selected_failure_category or diagnosis.failure_category)

def create_eval_case(trace: Trace, diagnosis: FailureDiagnosis, feedback: Feedback, repository: EvalCaseRepository) -> EvalCase | None:
    if not feedback.diagnosis_confirmed and not feedback.selected_root_cause_step and not feedback.selected_failure_category: return None
    step, category=resolve_effective_diagnosis(diagnosis, feedback)
    if not step or not category: return None
    existing=repository.find_by_trace(trace.trace_id)
    if existing: return existing
    target=next((span for span in trace.spans if span.step_name==step), None)
    intake=next((span for span in trace.spans if span.step_name=="intake"), None)
    if target is None or intake is None: return None
    original=RawDocument.model_validate(intake.serialized_input)
    case=EvalCase(source_trace_id=trace.trace_id,original_input=original,failing_step=step,failure_category=category,bad_output=target.serialized_output,expected_output=feedback.corrected_output,pipeline_version=trace.pipeline_version)
    repository.save(case)
    return case
