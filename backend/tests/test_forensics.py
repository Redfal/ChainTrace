from datetime import datetime, timezone
from types import SimpleNamespace
import json
import pytest
from fastapi.testclient import TestClient
from backend.app.main import app
import backend.app.main as main_module
from backend.app.pipeline.models import *
from backend.app.services.failure_analyzer import FailureAnalyzer
from backend.app.core.exceptions import GroqAPIError, MalformedLLMResponse
from backend.app.services.llm import GroqLLMService

def make_trace(extraction_output, classification_output, summary_output, extraction_validation=None):
    trace_id=uuid4(); document_id=uuid4(); started=datetime.now(timezone.utc)
    def span(name,index,input_value,output_value,status=SpanStatus.SUCCESS,confidence=.9,validations=None):
        return Span(trace_id=trace_id,step_name=name,step_index=index,started_at=started,ended_at=started,latency_ms=10,serialized_input=input_value,serialized_output=output_value,status=status,confidence=confidence,validation_results=validations or [])
    intake_output={"document_id":str(document_id),"original_text":"Service Agreement.","normalized_text":"Service Agreement.","metadata":{}}
    spans=[span("intake",0,{"text":intake_output["original_text"]},intake_output,confidence=None),span("extraction",1,intake_output,extraction_output,validations=extraction_validation),span("classification",2,intake_output,classification_output),span("summarization",3,intake_output,summary_output)]
    return Trace(trace_id=trace_id,document_id=document_id,started_at=started,ended_at=started,pipeline_version="test",spans=spans,final_output=None)

def hallucination_trace():
    validation=ValidationResult(validator_name="extraction_grounding",passed=False,score=0,message="Unsupported extracted values found.",evidence=["people: John Smith"],severity=Severity.WARNING)
    return make_trace({"people":[{"name":"John Smith"}],"organizations":[],"dates":[],"monetary_amounts":[],"key_terms":[],"confidence":.9},{"document_type":"contract","confidence":.9,"reasoning":"Agreement."},{"title":"Contract","overview":"John Smith is a party.","key_points":[],"important_entities":["John Smith"],"important_dates":[],"important_amounts":[],"confidence":.9},[validation])

def test_extraction_hallucination_and_propagation():
    diagnosis=FailureAnalyzer().analyze(hallucination_trace())
    assert diagnosis.root_cause_step=="extraction"
    assert diagnosis.failure_category==FailureType.EXTRACTION_HALLUCINATION
    assert diagnosis.propagation[0].affected_step=="summarization"
    assert diagnosis.evidence[0].validator=="extraction_grounding"

def test_misclassification_diagnosis():
    trace=make_trace({"people":[],"organizations":[],"dates":[],"monetary_amounts":[],"key_terms":[],"confidence":.9},{"document_type":"correspondence","confidence":.9,"reasoning":"Letter."},{"title":"Correspondence","overview":"Letter.","key_points":[],"important_entities":[],"important_dates":[],"important_amounts":[],"confidence":.9})
    diagnosis=FailureAnalyzer().analyze(trace)
    assert diagnosis.root_cause_step=="classification" and diagnosis.failure_category==FailureType.MISCLASSIFICATION

def test_context_loss_and_technical_failure():
    trace=make_trace({"termination_notice":"60 days","confidence":.9},{"document_type":"contract","confidence":.9,"reasoning":"Agreement."},{"title":"Contract","overview":"Agreement.","key_points":[],"important_entities":[],"important_dates":[],"important_amounts":[],"confidence":.9})
    diagnosis=FailureAnalyzer().analyze(trace)
    assert diagnosis.root_cause_step=="summarization" and diagnosis.failure_category==FailureType.CONTEXT_LOSS
    failed=hallucination_trace(); failed.spans[1].status=SpanStatus.FAILURE; failed.spans[1].error_type="GroqAPIError"; failed.spans[1].error_message="timeout"
    diagnosis=FailureAnalyzer().analyze(failed)
    assert diagnosis.root_cause_step=="extraction" and diagnosis.failure_category==FailureType.MODEL_ERROR

class JudgeCompletions:
    def __init__(self,payload=None,error=None): self.payload=payload; self.error=error
    def create(self,**kwargs):
        if self.error: raise self.error
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(self.payload)))],usage=None)
class JudgeClient:
    def __init__(self,payload=None,error=None): self.chat=SimpleNamespace(completions=JudgeCompletions(payload,error))

def test_judge_parsing_prompt_failure_and_unknown():
    payload={"quality_score":1,"is_problematic":True,"reason":"The instruction was ignored.","confidence":.92,"failure_category":"prompt_failure"}
    trace=make_trace({"people":[],"organizations":[],"dates":[],"monetary_amounts":[],"key_terms":[],"confidence":.9},{"document_type":"contract","confidence":.9,"reasoning":"ok"},{"title":"Contract","overview":"ok","key_points":[],"important_entities":[],"important_dates":[],"important_amounts":[],"confidence":.9})
    diagnosis=FailureAnalyzer(GroqLLMService(client=JudgeClient(payload))).analyze(trace)
    assert diagnosis.failure_category==FailureType.PROMPT_FAILURE and any(item.source==DiagnosisSource.LLM_JUDGE for item in diagnosis.step_evaluations)
    unknown_payload={"quality_score":3,"is_problematic":False,"reason":"Evidence is insufficient.","confidence":.3,"failure_category":"unknown"}
    unknown=FailureAnalyzer(GroqLLMService(client=JudgeClient(unknown_payload))).analyze(trace)
    assert unknown.failure_category==FailureType.UNKNOWN and unknown.root_cause_step is None

def test_judge_malformed_response_and_api_failure():
    malformed=JudgeClient()
    malformed.chat.completions.create=lambda **kwargs: SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="not json"))],usage=None)
    trace=make_trace({"people":[],"organizations":[],"dates":[],"monetary_amounts":[],"key_terms":[],"confidence":.9},{"document_type":"contract","confidence":.9,"reasoning":"ok"},{"title":"Contract","overview":"ok","key_points":[],"important_entities":[],"important_dates":[],"important_amounts":[],"confidence":.9})
    with pytest.raises(MalformedLLMResponse): FailureAnalyzer(GroqLLMService(client=malformed)).analyze(trace)
    with pytest.raises(GroqAPIError): FailureAnalyzer(GroqLLMService(client=JudgeClient(error=RuntimeError("judge down")))).analyze(trace)

def test_diagnosis_api_persistence_and_missing_diagnosis():
    trace=hallucination_trace(); main_module.repo.save_trace(trace); main_module.index_trace(trace)
    main_module.analyzer=FailureAnalyzer()
    client=TestClient(app)
    response=client.post(f"/api/v1/traces/{trace.trace_id}/diagnose")
    assert response.status_code==200 and response.json()["root_cause_step"]=="extraction"
    retrieved=client.get(f"/api/v1/traces/{trace.trace_id}/diagnosis")
    assert retrieved.status_code==200 and retrieved.json()["failure_category"]=="extraction_hallucination"
    assert client.get(f"/api/v1/traces/{uuid4()}/diagnosis").status_code==404
    assert client.post(f"/api/v1/traces/{uuid4()}/diagnose").status_code==404
