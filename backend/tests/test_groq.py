import json
from types import SimpleNamespace
import pytest
from backend.app.core.exceptions import GroqAPIError, InvalidLLMOutput, MalformedLLMResponse, MissingGroqAPIKey
from backend.app.pipeline.models import *
from backend.app.pipeline.pipeline import Pipeline
from backend.app.pipeline.steps import GroqClassificationStep, GroqExtractionStep, GroqSummarizationStep
from backend.app.services.llm import GroqLLMService

def response_for(payload, prompt_tokens=10, completion_tokens=5):
    usage=SimpleNamespace(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens, total_tokens=prompt_tokens+completion_tokens)
    message=SimpleNamespace(content=json.dumps(payload)); choice=SimpleNamespace(message=message)
    return SimpleNamespace(choices=[choice], usage=usage)

class FakeCompletions:
    def __init__(self, response=None, error=None): self.response=response; self.error=error; self.calls=[]
    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error: raise self.error
        return self.response
class FakeClient:
    def __init__(self, response=None, error=None): self.chat=SimpleNamespace(completions=FakeCompletions(response,error))

def test_structured_extraction_and_metadata():
    client=FakeClient(response_for({"people":[{"name":"Maya"}],"organizations":[],"dates":[],"monetary_amounts":[],"key_terms":["support"],"confidence":0.9}))
    step=GroqExtractionStep(GroqLLMService(client=client, model="test-model"))
    result=step.run(NormalizedDocument(document_id=uuid4(),original_text="Maya provides support.",normalized_text="Maya provides support."))
    assert result.people[0].name=="Maya" and step.last_response.total_tokens==15
    assert client.chat.completions.calls[0]["response_format"]=={"type":"json_object"}

def test_extraction_accepts_llm_entity_string_shorthand():
    client=FakeClient(response_for({
        "people": ["Maya"],
        "organizations": ["Acme Corp", "Beta Ltd"],
        "dates": ["2026-08-19"],
        "monetary_amounts": [],
        "key_terms": [],
        "confidence": .9,
    }))
    result=GroqExtractionStep(GroqLLMService(client=client)).run(
        NormalizedDocument(document_id=uuid4(), original_text="Acme Corp", normalized_text="Acme Corp")
    )
    assert [item.name for item in result.organizations]==["Acme Corp", "Beta Ltd"]
    assert result.people[0].name=="Maya"
    assert result.dates[0].value=="2026-08-19"

def test_classification_and_summary():
    classification_client=FakeClient(response_for({"document_type":"invoice","confidence":0.88,"reasoning":"Invoice marker."}))
    classification=GroqClassificationStep(GroqLLMService(client=classification_client))
    doc=NormalizedDocument(document_id=uuid4(),original_text="Invoice",normalized_text="Invoice")
    result=classification.run(doc, ExtractionResult(confidence=.8))
    assert result.document_type==DocumentType.INVOICE
    summary_client=FakeClient(response_for({"title":"Invoice","overview":"A bill.","key_points":[],"important_entities":[],"important_dates":[],"important_amounts":[],"confidence":.8}))
    summary=GroqSummarizationStep(GroqLLMService(client=summary_client)).run(doc, ExtractionResult(confidence=.8), result)
    assert summary.title=="Invoice"

def test_classification_normalizes_provider_aliases_and_marks_missing_confidence_neutral():
    client=FakeClient(response_for({
        "document_type":"invoice",
        "heuristic":"The text starts with invoice.",
        "evidence":["invoice"],
    }))
    result=GroqClassificationStep(GroqLLMService(client=client)).run(
        NormalizedDocument(document_id=uuid4(), original_text="Invoice", normalized_text="Invoice")
    )
    assert result.document_type==DocumentType.INVOICE
    assert result.reasoning=="The text starts with invoice."
    assert result.confidence==.5

def test_summary_normalizes_invoice_provider_shape():
    client=FakeClient(response_for({
        "document_type":"invoice",
        "number":"1001",
        "parties":{"sender":["Acme Corp"],"client":["Beta Ltd"]},
        "dates":[],
        "monetary_amounts":[{"amount":1250.0,"currency":"USD"}],
        "payment_terms":"Amount due upon receipt",
        "key_terms":["consulting services"],
    }))
    result=GroqSummarizationStep(GroqLLMService(client=client)).run(
        NormalizedDocument(document_id=uuid4(), original_text="Invoice", normalized_text="Invoice"),
        ExtractionResult(confidence=.8),
        ClassificationResult(document_type=DocumentType.INVOICE, confidence=.8, reasoning="Invoice"),
    )
    assert result.title=="Invoice summary"
    assert "Document number: 1001" in result.key_points
    assert "Payment terms: Amount due upon receipt" in result.key_points
    assert result.important_entities==["Acme Corp", "Beta Ltd"]
    assert result.important_amounts[0].amount==1250.0
    assert result.confidence==.5

def test_malformed_and_invalid_outputs():
    malformed=FakeClient(response_for({}))
    malformed.chat.completions.create=lambda **kwargs: SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="not json"))],usage=None)
    with pytest.raises(MalformedLLMResponse): GroqLLMService(client=malformed).complete_json("p", ExtractionResult, "s")
    invalid=FakeClient(response_for({"confidence":2}))
    with pytest.raises(InvalidLLMOutput): GroqLLMService(client=invalid).complete_json("p", ExtractionResult, "s")

def test_groq_error_and_missing_key():
    with pytest.raises(GroqAPIError): GroqLLMService(client=FakeClient(error=RuntimeError("down"))).complete_json("p", ExtractionResult, "s")
    with pytest.raises(MissingGroqAPIKey): GroqLLMService(api_key="").complete_json("p", ExtractionResult, "s")

def test_real_steps_trace_llm_metadata_and_validators():
    extraction_client=FakeClient(response_for({"people":[],"organizations":[{"name":"Acme Corp"}],"dates":[],"monetary_amounts":[],"key_terms":[],"confidence":.9}))
    classification_client=FakeClient(response_for({"document_type":"contract","confidence":.9,"reasoning":"Agreement."}))
    summary_client=FakeClient(response_for({"title":"Contract","overview":"Agreement.","key_points":[],"important_entities":["Acme Corp"],"important_dates":[],"important_amounts":[],"confidence":.9}))
    pipeline=Pipeline(extraction_step=GroqExtractionStep(GroqLLMService(client=extraction_client)),classification_step=GroqClassificationStep(GroqLLMService(client=classification_client)),summarization_step=GroqSummarizationStep(GroqLLMService(client=summary_client)))
    trace=pipeline.run(RawDocument(text="Agreement with Acme Corp."))
    assert trace.status==TraceStatus.SUCCESS
    assert all(span.model_name=="openai/gpt-oss-120b" and span.prompt and span.raw_model_response for span in trace.spans[1:])
    assert trace.spans[1].validation_results
