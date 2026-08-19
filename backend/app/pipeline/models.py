from datetime import date, datetime, timezone
from enum import Enum
from typing import Any
from uuid import UUID, uuid4
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

def now() -> datetime: return datetime.now(timezone.utc)

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", use_enum_values=False)

class RawDocument(StrictModel):
    document_id: UUID = Field(default_factory=uuid4)
    text: str = Field(min_length=1)
    metadata: dict[str, str] = Field(default_factory=dict)
    @field_validator("text")
    @classmethod
    def non_blank(cls, value: str) -> str:
        if not value.strip(): raise ValueError("document text cannot be blank")
        return value

class NormalizedDocument(StrictModel):
    document_id: UUID
    original_text: str = Field(min_length=1)
    normalized_text: str = Field(min_length=1)
    metadata: dict[str, str] = Field(default_factory=dict)

class PersonEntity(StrictModel): name: str = Field(min_length=1)
class OrganizationEntity(StrictModel): name: str = Field(min_length=1)
class DateEntity(StrictModel): value: str = Field(min_length=1); normalized: date | None = None
class MonetaryAmount(StrictModel):
    amount: float
    currency: str = Field(min_length=3, max_length=3)
    text: str | None = None
    @field_validator("currency")
    @classmethod
    def currency_code(cls, value: str) -> str: return value.upper()

class ExtractionResult(StrictModel):
    people: list[PersonEntity] = Field(default_factory=list)
    organizations: list[OrganizationEntity] = Field(default_factory=list)
    dates: list[DateEntity] = Field(default_factory=list)
    monetary_amounts: list[MonetaryAmount] = Field(default_factory=list)
    key_terms: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0, le=1)

    @field_validator("people", "organizations", "dates", mode="before")
    @classmethod
    def normalize_entity_shorthand(cls, value: Any, info):
        """Accept the common LLM shorthand while preserving typed entities."""
        if value is None:
            return []
        if not isinstance(value, list):
            return value
        field_name = info.field_name
        value_key = "value" if field_name == "dates" else "name"
        normalized = []
        for item in value:
            if isinstance(item, str):
                normalized.append({value_key: item})
            else:
                normalized.append(item)
        return normalized

class DocumentType(str, Enum): CONTRACT="contract"; INVOICE="invoice"; REPORT="report"; CORRESPONDENCE="correspondence"; UNKNOWN="unknown"
class ClassificationResult(StrictModel):
    document_type: DocumentType
    confidence: float = Field(ge=0, le=1)
    reasoning: str = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def normalize_provider_fields(cls, value: Any):
        """Normalize common provider aliases without hiding invalid classifications."""
        if not isinstance(value, dict):
            return value
        normalized = dict(value)
        if "reasoning" not in normalized:
            heuristic = normalized.pop("heuristic", None)
            evidence = normalized.pop("evidence", None)
            if heuristic is not None:
                normalized["reasoning"] = str(heuristic)
            elif evidence is not None:
                normalized["reasoning"] = str(evidence)
        if "confidence" not in normalized:
            normalized["confidence"] = 0.5
        return normalized

class SummaryResult(StrictModel):
    title: str = Field(min_length=1); overview: str = Field(min_length=1)
    key_points: list[str] = Field(default_factory=list)
    important_entities: list[str] = Field(default_factory=list)
    important_dates: list[str] = Field(default_factory=list)
    important_amounts: list[MonetaryAmount] = Field(default_factory=list)
    confidence: float = Field(ge=0, le=1)

    @model_validator(mode="before")
    @classmethod
    def normalize_provider_fields(cls, value: Any):
        """Map known provider summary aliases into the stable summary contract."""
        if not isinstance(value, dict):
            return value
        normalized = dict(value)
        document_type = str(normalized.pop("document_type", "document")).replace("_", " ").title()
        number = normalized.pop("number", None)
        parties = normalized.pop("parties", None)
        provider_dates = normalized.pop("dates", None)
        provider_amounts = normalized.pop("monetary_amounts", None)
        payment_terms = normalized.pop("payment_terms", None)
        provider_key_terms = normalized.pop("key_terms", None)

        if "title" not in normalized:
            normalized["title"] = f"{document_type} summary"
        if "overview" not in normalized:
            normalized["overview"] = str(payment_terms or f"Summary of the {document_type.lower()} document.")
        if "confidence" not in normalized:
            normalized["confidence"] = 0.5

        key_points = list(normalized.get("key_points") or [])
        if number is not None:
            key_points.append(f"Document number: {number}")
        if payment_terms:
            key_points.append(f"Payment terms: {payment_terms}")
        if provider_key_terms:
            key_points.extend(str(item) for item in provider_key_terms)
        normalized["key_points"] = key_points

        entities = list(normalized.get("important_entities") or [])
        if isinstance(parties, dict):
            for party_values in parties.values():
                if isinstance(party_values, list):
                    entities.extend(str(item) for item in party_values)
                elif party_values is not None:
                    entities.append(str(party_values))
        elif isinstance(parties, list):
            entities.extend(str(item) for item in parties)
        normalized["important_entities"] = entities
        if provider_dates is not None:
            normalized["important_dates"] = list(normalized.get("important_dates") or []) + [
                item.get("value", str(item)) if isinstance(item, dict) else str(item)
                for item in provider_dates
            ]
        if provider_amounts is not None:
            normalized["important_amounts"] = list(normalized.get("important_amounts") or []) + provider_amounts
        return normalized

class SpanStatus(str, Enum): SUCCESS="success"; DEGRADED="degraded"; WARNING="degraded"; FAILURE="failure"
class TraceStatus(str, Enum): SUCCESS="success"; DEGRADED="degraded"; FAILURE="failure"
class Severity(str, Enum): INFO="info"; WARNING="warning"; ERROR="error"
class ValidationResult(StrictModel):
    validator_name: str; passed: bool; score: float | None = Field(default=None, ge=0, le=1)
    message: str; evidence: list[str] = Field(default_factory=list); details: dict[str, Any] = Field(default_factory=dict); severity: Severity

class Span(StrictModel):
    span_id: UUID = Field(default_factory=uuid4); trace_id: UUID
    parent_span_id: UUID | None = None; step_name: str; step_index: int = Field(ge=0)
    started_at: datetime; ended_at: datetime | None = None; latency_ms: float | None = None
    status: SpanStatus = SpanStatus.SUCCESS; serialized_input: Any = None; serialized_output: Any = None
    provider: str | None = None; prompt: str | None = None; raw_model_response: Any = None; model_name: str | None = None
    input_tokens: int | None = None; output_tokens: int | None = None; total_tokens: int | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    validation_results: list[ValidationResult] = Field(default_factory=list)
    error_type: str | None = None; error_message: str | None = None; metadata: dict[str, Any] = Field(default_factory=dict)

class TraceSummary(StrictModel):
    trace_id: UUID; created_at: datetime; status: TraceStatus; document_type: DocumentType | None = None
    total_latency_ms: float = 0; span_count: int = 0; failed_step_count: int = 0; degraded_step_count: int = 0
    average_confidence: float | None = None

class Trace(StrictModel):
    trace_id: UUID = Field(default_factory=uuid4); document_id: UUID; started_at: datetime
    ended_at: datetime | None = None; status: TraceStatus = TraceStatus.SUCCESS; spans: list[Span] = Field(default_factory=list)
    final_output: SummaryResult | None = None; error: str | None = None; pipeline_version: str
    summary: TraceSummary | None = None

class FailureType(str, Enum):
    EXTRACTION_HALLUCINATION="extraction_hallucination"; MISCLASSIFICATION="misclassification"; PROPAGATION_ERROR="propagation_error"; PROMPT_FAILURE="prompt_failure"; CONTEXT_LOSS="context_loss"; SCHEMA_FAILURE="schema_failure"; MODEL_ERROR="model_error"; UNKNOWN="unknown"
class DiagnosisSource(str, Enum): DETERMINISTIC="deterministic"; LLM_JUDGE="llm_judge"; HUMAN="human"; HYBRID="hybrid"
class StepEvaluation(StrictModel):
    span_id: UUID; step_name: str; quality_score: int = Field(ge=1, le=5)
    is_problematic: bool; reason: str; confidence: float = Field(ge=0, le=1)
    failure_category: FailureType | None = None; source: DiagnosisSource
class JudgeEvaluation(StrictModel):
    quality_score: int = Field(ge=1, le=5); is_problematic: bool; reason: str
    confidence: float = Field(ge=0, le=1); failure_category: FailureType | None = None
class EvidenceItem(StrictModel):
    span_id: UUID | None = None; step_name: str; evidence_type: str; description: str
    input_excerpt: str | None = None; output_excerpt: str | None = None; validator: str | None = None
class PropagationItem(StrictModel):
    source_span_id: UUID; source_step: str; affected_span_id: UUID; affected_step: str; description: str
class FailureDiagnosis(StrictModel):
    diagnosis_id: UUID = Field(default_factory=uuid4); trace_id: UUID; root_cause_span_id: UUID | None = None; root_cause_step: str | None = None
    failure_category: FailureType; diagnosis_confidence: float = Field(ge=0, le=1); summary: str
    evidence: list[EvidenceItem] = Field(default_factory=list); propagation: list[PropagationItem] = Field(default_factory=list)
    step_evaluations: list[StepEvaluation] = Field(default_factory=list); created_at: datetime = Field(default_factory=now); source: DiagnosisSource
class FeedbackLabel(str, Enum): GOOD="good"; BAD="bad"; DEGRADED="degraded"
class Feedback(StrictModel):
    feedback_id: UUID = Field(default_factory=uuid4); trace_id: UUID; diagnosis_confirmed: bool
    selected_root_cause_step: str | None = None; selected_failure_category: FailureType | None = None
    corrected_output: Any = None; comment: str | None = None; created_at: datetime = Field(default_factory=now)
    generated_eval_case_id: UUID | None = None
class FeedbackRequest(StrictModel):
    diagnosis_confirmed: bool = False; selected_root_cause_step: str | None = None; selected_failure_category: FailureType | None = None
    corrected_output: Any = None; comment: str | None = None
class EvalCase(StrictModel):
    eval_case_id: UUID = Field(default_factory=uuid4); source_trace_id: UUID; original_input: RawDocument; failing_step: str
    failure_category: FailureType; bad_output: Any = None; expected_output: Any = None; pipeline_version: str
    created_from_feedback: bool = True; created_at: datetime = Field(default_factory=now); active: bool = True
class EvalRun(StrictModel):
    run_id: UUID = Field(default_factory=uuid4); pipeline_version: str; started_at: datetime; completed_at: datetime | None = None
    total_cases: int = 0; fixed: int = 0; still_failing: int = 0; indeterminate: int = 0; execution_errors: int = 0
    results: list["RegressionResult"] = Field(default_factory=list)
class RegressionStatus(str, Enum): FIXED="fixed"; STILL_FAILING="still_failing"; INDETERMINATE="indeterminate"; EXECUTION_ERROR="execution_error"
class RegressionResult(StrictModel):
    eval_case_id: UUID; status: RegressionStatus; previous_failure_category: FailureType; current_trace_id: UUID | None = None; reason: str
class PipelineResult(StrictModel): trace_id: UUID; final_output: SummaryResult | None; trace_status: TraceStatus
