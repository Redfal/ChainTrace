from uuid import uuid4
from pathlib import Path
import pytest
from backend.app.pipeline.models import *
from backend.app.pipeline.pipeline import Pipeline
from backend.app.pipeline.steps import IntakeStep, MockExtractionStep, MockClassificationStep, MockSummarizationStep
from backend.app.storage.json_traces import JsonTraceRepository
from backend.app.validators.validators import *

def test_models_and_intake():
    raw=RawDocument(text="  Hello   world ", metadata={"source":"test"}); normalized=IntakeStep().run(raw)
    assert normalized.normalized_text=="Hello world" and normalized.original_text.startswith("  ")
    with pytest.raises(ValueError): RawDocument(text=" ")

def test_grounding_and_currency():
    source="Agreement between Acme Corp and Beta Ltd. USD 100."
    result=ExtractionResult(organizations=[OrganizationEntity(name="Acme Corp"),OrganizationEntity(name="John Smith")], monetary_amounts=[MonetaryAmount(amount=100,currency="USD",text="USD 100")], confidence=.8)
    grounding=extraction_grounding(source,result)[0]
    assert not grounding.passed and "John Smith" in grounding.evidence[0]
    assert currency_consistency(source,result).passed

def test_low_classification_confidence():
    result=ClassificationResult(document_type=DocumentType.UNKNOWN,confidence=.4,reasoning="ambiguous")
    assert not classification_confidence(result).passed

def test_pipeline_has_four_ordered_spans():
    trace=Pipeline(extraction_step=MockExtractionStep(), classification_step=MockClassificationStep(), summarization_step=MockSummarizationStep()).run(RawDocument(text="Agreement between Acme Corp and Beta Ltd. for USD 5000."))
    assert len(trace.spans)==4
    assert [s.step_name for s in trace.spans]==["intake","extraction","classification","summarization"]
    assert all(s.ended_at and s.latency_ms is not None and s.serialized_input is not None and s.serialized_output is not None for s in trace.spans)
    test_dir=Path("data/test-traces"); repo=JsonTraceRepository(test_dir); repo.save_trace(trace); loaded=repo.load_trace(trace.trace_id)
    assert loaded.trace_id==trace.trace_id
    (test_dir/f"{trace.trace_id}.json").unlink()

def test_pipeline_failure_records_failed_span():
    class Failing:
        def run(self, document): raise RuntimeError("boom")
    pipeline=Pipeline(extraction_step=Failing())
    with pytest.raises(RuntimeError): pipeline.run(RawDocument(text="hello"))
    assert pipeline.last_trace.spans[1].status==SpanStatus.FAILURE and pipeline.last_trace.spans[1].error_message=="boom"
