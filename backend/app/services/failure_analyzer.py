"""Hybrid, evidence-first failure forensics for an existing trace."""
import json
from typing import Any
from ..core.exceptions import PipelineError
from ..pipeline.models import *
from ..pipeline.prompts import JUDGE_SYSTEM, diagnosis_judge_prompt
from ..services.llm import GroqLLMService

class FailureAnalyzer:
    def __init__(self, judge: GroqLLMService | None = None): self.judge=judge or GroqLLMService()

    def analyze(self, trace: Trace) -> FailureDiagnosis:
        if not trace.spans: raise PipelineError("Cannot diagnose a trace with no spans")
        evaluations: list[StepEvaluation]=[]; evidence: list[EvidenceItem]=[]; deterministic_categories: list[FailureType]=[]; used_judge=False
        prepared=[]
        for span in sorted(trace.spans, key=lambda item: item.step_index):
            evaluation, findings, category=self._deterministic_evaluation(trace, span)
            prepared.append((span,evaluation,findings,category)); evidence.extend(findings)
            if category: deterministic_categories.append(category)
        deterministic_root=any(evaluation is not None and (evaluation.is_problematic or evaluation.failure_category is not None) for _,evaluation,_,_ in prepared)
        for span, evaluation, _, _ in prepared:
            if evaluation is None and not deterministic_root:
                result=self._judge_span(span)
                evaluation=StepEvaluation(span_id=span.span_id, step_name=span.step_name, quality_score=result.quality_score, is_problematic=result.is_problematic, reason=result.reason, confidence=result.confidence, failure_category=result.failure_category, source=DiagnosisSource.LLM_JUDGE)
                used_judge=True
            elif evaluation is None:
                evaluation=StepEvaluation(span_id=span.span_id,step_name=span.step_name,quality_score=5,is_problematic=False,reason="No deterministic issue was found in this downstream step.",confidence=.8,source=DiagnosisSource.DETERMINISTIC)
            evaluations.append(evaluation)

        root_index=next((index for index, item in enumerate(evaluations) if item.is_problematic and item.quality_score <= 2), None)
        root_eval=evaluations[root_index] if root_index is not None else None
        root_span=trace.spans[root_index] if root_index is not None else None
        category=(root_eval.failure_category if root_eval and root_eval.failure_category else (deterministic_categories[0] if deterministic_categories else FailureType.UNKNOWN))
        propagation=self._propagation(trace, root_span, evidence) if root_span else []
        if root_eval is None:
            summary="The available trace evidence is insufficient to identify a reliable root cause."
            confidence=.25
        else:
            summary=f"The earliest meaningful quality drop occurred at the {root_eval.step_name} step: {root_eval.reason}"
            confidence=min(1.0, max(.35, root_eval.confidence + (.05 if evidence else 0)))
        source=DiagnosisSource.HYBRID if used_judge and evidence else (DiagnosisSource.LLM_JUDGE if used_judge else DiagnosisSource.DETERMINISTIC)
        return FailureDiagnosis(trace_id=trace.trace_id, root_cause_span_id=root_span.span_id if root_span else None, root_cause_step=root_span.step_name if root_span else None, failure_category=category, diagnosis_confidence=round(confidence, 4), summary=summary, evidence=evidence, propagation=propagation, step_evaluations=evaluations, source=source)

    def _deterministic_evaluation(self, trace: Trace, span: Span):
        findings: list[EvidenceItem]=[]; category=None
        if span.status == SpanStatus.FAILURE:
            category=FailureType.MODEL_ERROR if span.error_type and ("Groq" in span.error_type or "Provider" in span.error_type) else FailureType.UNKNOWN
            return StepEvaluation(span_id=span.span_id,step_name=span.step_name,quality_score=1,is_problematic=True,reason=f"Technical failure: {span.error_type or 'step exception'}: {span.error_message or 'unknown error'}",confidence=.99,failure_category=category,source=DiagnosisSource.DETERMINISTIC), [EvidenceItem(span_id=span.span_id,step_name=span.step_name,evidence_type="technical_failure",description=span.error_message or "The step failed.",input_excerpt=_excerpt(span.serialized_input),output_excerpt=_excerpt(span.serialized_output))], category
        for validation in span.validation_results:
            if validation.passed: continue
            evidence_type="validator_failure"
            if validation.validator_name == "extraction_grounding": category=FailureType.EXTRACTION_HALLUCINATION; evidence_type="grounding_mismatch"
            detail=f"{validation.message} Evidence: {', '.join(validation.evidence[:5])}" if validation.evidence else validation.message
            findings.append(EvidenceItem(span_id=span.span_id,step_name=span.step_name,evidence_type=evidence_type,description=detail,input_excerpt=_excerpt(span.serialized_input),output_excerpt=_excerpt(span.serialized_output),validator=validation.validator_name))
        if span.step_name == "classification":
            expected=_expected_document_type(trace); actual=(span.serialized_output or {}).get("document_type") if isinstance(span.serialized_output,dict) else None
            if expected and actual and expected != DocumentType.UNKNOWN and actual != expected.value:
                category=FailureType.MISCLASSIFICATION
                findings.append(EvidenceItem(span_id=span.span_id,step_name=span.step_name,evidence_type="classification_mismatch",description=f"Document evidence suggests {expected.value}, but classification returned {actual}.",input_excerpt=_excerpt(span.serialized_input),output_excerpt=_excerpt(span.serialized_output)))
        if span.step_name == "summarization":
            context_item=_context_loss(trace, span)
            if context_item:
                findings.append(context_item); category=FailureType.CONTEXT_LOSS
        if category or findings or span.status == SpanStatus.DEGRADED:
            reason=findings[0].description if findings else "The step completed with degraded status or low confidence."
            score=1 if category in (FailureType.EXTRACTION_HALLUCINATION,FailureType.MISCLASSIFICATION,FailureType.CONTEXT_LOSS) else 3
            return StepEvaluation(span_id=span.span_id,step_name=span.step_name,quality_score=score,is_problematic=score<=2,reason=reason,confidence=.96 if category else .65,failure_category=category,source=DiagnosisSource.DETERMINISTIC), findings, category
        if span.step_name == "intake":
            return StepEvaluation(span_id=span.span_id,step_name=span.step_name,quality_score=5,is_problematic=False,reason="Intake completed deterministically.",confidence=1.0,source=DiagnosisSource.DETERMINISTIC), [], None
        return None, [], None

    def _judge_span(self, span: Span) -> JudgeEvaluation:
        prompt=diagnosis_judge_prompt(span.step_name,_excerpt(span.serialized_input,1800),_excerpt(span.serialized_output,1800),span.prompt or "",json.dumps([item.model_dump(mode="json") for item in span.validation_results]))
        return self.judge.complete_json(prompt, JudgeEvaluation, JUDGE_SYSTEM).parsed

    def _propagation(self, trace: Trace, root: Span | None, evidence: list[EvidenceItem]) -> list[PropagationItem]:
        if root is None: return []
        terms=[]
        for item in evidence:
            if item.span_id == root.span_id:
                terms.extend(_terms(item.description))
        result=[]
        for span in trace.spans:
            if span.step_index <= root.step_index: continue
            output=_excerpt(span.serialized_output,3000).lower()
            if terms and any(term.lower() in output for term in terms):
                result.append(PropagationItem(source_span_id=root.span_id,source_step=root.step_name,affected_span_id=span.span_id,affected_step=span.step_name,description=f"Evidence from {root.step_name} is present in the {span.step_name} output."))
        return result

def _expected_document_type(trace: Trace) -> DocumentType | None:
    intake=next((span for span in trace.spans if span.step_name == "intake"), None)
    text=_excerpt(intake.serialized_output if intake else None,4000).lower()
    if "invoice" in text or "amount due" in text: return DocumentType.INVOICE
    if "agreement" in text or "contract" in text: return DocumentType.CONTRACT
    if "dear " in text or "regards" in text: return DocumentType.CORRESPONDENCE
    if "report" in text or "quarter" in text: return DocumentType.REPORT
    return DocumentType.UNKNOWN

def _context_loss(trace: Trace, summary_span: Span) -> EvidenceItem | None:
    extraction=next((span for span in trace.spans if span.step_name == "extraction"), None)
    if extraction is None or not isinstance(extraction.serialized_output,dict): return None
    summary_text=_excerpt(summary_span.serialized_output,5000).lower()
    candidates=[]
    for key,value in _flatten(extraction.serialized_output):
        if key in {"confidence","currency","amount"}: continue
        if isinstance(value,(str,int,float)) and len(str(value)) >= 4 and str(value).lower() not in summary_text: candidates.append(f"{key}={value}")
    if not candidates: return None
    return EvidenceItem(span_id=summary_span.span_id,step_name=summary_span.step_name,evidence_type="context_loss",description=f"Earlier extraction information is absent from the summary: {', '.join(candidates[:3])}",input_excerpt=_excerpt(summary_span.serialized_input),output_excerpt=_excerpt(summary_span.serialized_output))

def _flatten(value: Any, key: str = ""):
    if isinstance(value,dict):
        for child_key,child in value.items(): yield from _flatten(child, child_key)
    elif isinstance(value,list):
        for child in value: yield from _flatten(child,key)
    else: yield key,value

def _excerpt(value: Any, limit: int = 600) -> str:
    text=json.dumps(value, ensure_ascii=False, default=str) if not isinstance(value,str) else value
    return text[:limit]

def _terms(text: str) -> list[str]:
    return [term.strip(" .,:;") for term in text.split() if len(term.strip(" .,:;")) >= 4][:8]
