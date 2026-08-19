from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from backend.app.main import app
import backend.app.main as main_module
from backend.app.pipeline.models import *
from backend.app.services.failure_analyzer import FailureAnalyzer
from backend.app.services.regression_runner import RegressionRunner
from backend.app.storage.evals import EvalCaseRepository
from backend.app.storage.regression import RegressionRunRepository
from fastapi.testclient import TestClient
from backend.tests.test_forensics import hallucination_trace, make_trace

client=TestClient(app)

def test_feedback_confirmation_generates_eval_and_prevents_duplicate():
    trace=hallucination_trace(); main_module.repo.save_trace(trace); main_module.index_trace(trace)
    diagnosis=FailureAnalyzer().analyze(trace); main_module.diagnosis_repo.save(diagnosis)
    payload={"diagnosis_confirmed":True,"corrected_output":{"amounts":["$10,500"]},"comment":"The extractor added an extra zero."}
    first=client.post(f"/api/v1/traces/{trace.trace_id}/feedback",json=payload)
    assert first.status_code==200 and first.json()["generated_eval_case_id"]
    eval_id=first.json()["generated_eval_case_id"]
    second=client.post(f"/api/v1/traces/{trace.trace_id}/feedback",json=payload)
    assert second.status_code==200 and second.json()["generated_eval_case_id"]==eval_id
    retrieved=client.get(f"/api/v1/traces/{trace.trace_id}/feedback")
    assert retrieved.status_code==200 and retrieved.json()["comment"]==payload["comment"]
    listed=client.get("/api/v1/evals",params={"failure_category":"extraction_hallucination","failing_step":"extraction"})
    assert listed.status_code==200 and any(item["eval_case_id"]==eval_id for item in listed.json())
    assert client.get(f"/api/v1/evals/{eval_id}").status_code==200

def test_feedback_override_and_validation():
    trace=hallucination_trace(); main_module.repo.save_trace(trace); main_module.index_trace(trace); main_module.diagnosis_repo.save(FailureAnalyzer().analyze(trace))
    override={"diagnosis_confirmed":False,"selected_root_cause_step":"summarization","selected_failure_category":"context_loss","comment":"The summary omitted the corrected information."}
    response=client.post(f"/api/v1/traces/{trace.trace_id}/feedback",json=override)
    assert response.status_code==200
    invalid=client.post(f"/api/v1/traces/{trace.trace_id}/feedback",json={"diagnosis_confirmed":True,"selected_root_cause_step":"not-a-step"})
    assert invalid.status_code==422
    missing=client.post(f"/api/v1/traces/{uuid4()}/feedback",json={"diagnosis_confirmed":True})
    assert missing.status_code==404

class StubPipeline:
    def __init__(self, trace=None, error=None): self.version="test-current"; self.trace=trace; self.error=error
    def run(self, document):
        if self.error: raise self.error
        return self.trace

def eval_case(expected=None, category=FailureType.MISCLASSIFICATION):
    return EvalCase(source_trace_id=uuid4(),original_input=RawDocument(text="Service Agreement."),failing_step="classification",failure_category=category,bad_output={"document_type":"correspondence"},expected_output=expected,pipeline_version="v1")

def test_regression_fixed_still_failing_indeterminate_and_execution_error():
    fixed_trace=make_trace({"people":[],"organizations":[],"dates":[],"monetary_amounts":[],"key_terms":[],"confidence":.9},{"document_type":"contract","confidence":.9,"reasoning":"Agreement."},{"title":"Contract","overview":"ok","key_points":[],"important_entities":[],"important_dates":[],"important_amounts":[],"confidence":.9})
    failing_trace=make_trace({"people":[],"organizations":[],"dates":[],"monetary_amounts":[],"key_terms":[],"confidence":.9},{"document_type":"correspondence","confidence":.9,"reasoning":"Letter."},{"title":"Letter","overview":"ok","key_points":[],"important_entities":[],"important_dates":[],"important_amounts":[],"confidence":.9})
    cases=EvalCaseRepository(Path("data/test-evals")); runs=RegressionRunRepository(Path("data/test-regression-runs"))
    fixed=eval_case({"document_type":"contract"}); still=eval_case({"document_type":"contract"}); unknown=eval_case()
    for case in (fixed,still,unknown): cases.save(case)
    runner=RegressionRunner(StubPipeline(fixed_trace),cases,runs=runs)
    run=runner.run([fixed,unknown])
    assert run.fixed==1 and run.indeterminate==1 and run.execution_errors==0
    error_run=RegressionRunner(StubPipeline(error=RuntimeError("boom")),cases,runs=runs).run([still])
    assert error_run.execution_errors==1
    still_run=RegressionRunner(StubPipeline(failing_trace),cases,runs=runs).run([still])
    assert still_run.still_failing==1
    assert runs.load(run.run_id).run_id==run.run_id
