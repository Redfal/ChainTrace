from pathlib import Path
from fastapi.testclient import TestClient
from backend.app.core.exceptions import MissingGroqAPIKey
from backend.app.main import app
import backend.app.main as main_module
from backend.app.observability.stats import build_trace_summary, confidence_is_healthy, derive_trace_status
from backend.app.pipeline.models import *
from backend.app.pipeline.pipeline import Pipeline
from backend.app.pipeline.steps import MockClassificationStep, MockExtractionStep, MockSummarizationStep

client=TestClient(app)

def mock_pipeline(classification=None):
    return Pipeline(extraction_step=MockExtractionStep(), classification_step=classification or MockClassificationStep(), summarization_step=MockSummarizationStep())

def test_status_and_statistics_are_derived():
    pipeline=mock_pipeline(); trace=pipeline.run(RawDocument(text="Invoice: USD 12.00"))
    assert derive_trace_status(trace.spans)==TraceStatus.SUCCESS
    assert trace.status==TraceStatus.SUCCESS and trace.summary.span_count==4
    assert trace.summary.total_latency_ms >= 0 and trace.summary.average_confidence is not None
    trace.spans[1].status=SpanStatus.DEGRADED
    trace.summary=build_trace_summary(trace)
    assert derive_trace_status(trace.spans)==TraceStatus.DEGRADED and trace.summary.degraded_step_count==1
    trace.spans[1].status=SpanStatus.FAILURE
    assert derive_trace_status(trace.spans)==TraceStatus.FAILURE

def test_confidence_policy_is_centralized():
    assert confidence_is_healthy(.65)
    assert not confidence_is_healthy(.64)

def test_degraded_run_and_filter_endpoint():
    main_module.pipeline=mock_pipeline()
    response=client.post("/api/v1/pipeline/run",json={"text":"Update pending."})
    assert response.status_code==200 and response.json()["trace_status"]=="degraded"
    trace_id=response.json()["trace_id"]
    listed=client.get("/api/v1/traces",params={"status":"degraded","document_type":"unknown","limit":5,"offset":0})
    assert listed.status_code==200 and any(row["trace_id"]==trace_id for row in listed.json())

def test_failure_is_persisted_and_retrievable():
    class Failing:
        def run(self, document): raise MissingGroqAPIKey("missing")
    main_module.pipeline=Pipeline(extraction_step=Failing(), classification_step=MockClassificationStep(), summarization_step=MockSummarizationStep())
    response=client.post("/api/v1/pipeline/run",json={"text":"Agreement"})
    assert response.status_code==502
    trace_id=response.json()["detail"]["trace_id"]
    trace=client.get(f"/api/v1/traces/{trace_id}")
    assert trace.status_code==200 and trace.json()["status"]=="failure"
    assert trace.json()["spans"][1]["status"]=="failure"

def test_span_detail_and_missing_resources():
    main_module.pipeline=mock_pipeline()
    response=client.post("/api/v1/pipeline/run",json={"text":"Invoice: USD 12.00"})
    trace_id=response.json()["trace_id"]
    trace=client.get(f"/api/v1/traces/{trace_id}").json()
    span_id=trace["spans"][0]["span_id"]
    detail=client.get(f"/api/v1/traces/{trace_id}/spans/{span_id}")
    assert detail.status_code==200 and detail.json()["step_name"]=="intake"
    assert client.get(f"/api/v1/traces/{trace_id}/spans/not-a-span").status_code==404
    assert client.get("/api/v1/traces/not-a-trace").status_code==404
