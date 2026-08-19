import re
from abc import ABC, abstractmethod
from .models import *
from .prompts import classification_prompt, extraction_prompt, summary_prompt, EXTRACTION_SYSTEM, CLASSIFICATION_SYSTEM, SUMMARY_SYSTEM
from ..services.llm import GroqLLMService, LLMResponse

class IntakeStep:
    def run(self, document: RawDocument) -> NormalizedDocument:
        return NormalizedDocument(document_id=document.document_id, original_text=document.text, normalized_text=" ".join(document.text.split()), metadata=document.metadata)

class ExtractionStep(ABC):
    @abstractmethod
    def run(self, document: NormalizedDocument) -> ExtractionResult: ...

class GroqExtractionStep(ExtractionStep):
    def __init__(self, llm: GroqLLMService | None = None): self.llm=llm or GroqLLMService(); self.last_response: LLMResponse | None=None
    def run(self, document):
        self.last_response=self.llm.complete_json(extraction_prompt(document.normalized_text), ExtractionResult, EXTRACTION_SYSTEM)
        return self.last_response.parsed

class MockExtractionStep(ExtractionStep):
    def run(self, document):
        text = document.normalized_text
        orgs = [OrganizationEntity(name=x) for x in re.findall(r"\b[A-Z][A-Za-z]+(?:\s+(?:Corp|Ltd|Inc|LLC|Company))", text)]
        dates = [DateEntity(value=x) for x in re.findall(r"\b(?:\d{4}-\d{2}-\d{2}|\w+\s+\d{1,2},\s+\d{4})\b", text)]
        amounts = [MonetaryAmount(amount=float(a.replace(",", "")), currency=c.upper(), text=f"{c} {a}") for c,a in re.findall(r"\b(USD|EUR|GBP)\s*([\d,]+(?:\.\d{2})?)", text, re.I)]
        return ExtractionResult(organizations=orgs, dates=dates, monetary_amounts=amounts, confidence=0.86)

class ClassificationStep(ABC):
    @abstractmethod
    def run(self, document: NormalizedDocument, extraction: ExtractionResult | None = None) -> ClassificationResult: ...

class GroqClassificationStep(ClassificationStep):
    def __init__(self, llm: GroqLLMService | None = None): self.llm=llm or GroqLLMService(); self.last_response: LLMResponse | None=None
    def run(self, document, extraction=None):
        extraction_json=extraction.model_dump_json() if extraction else ""
        self.last_response=self.llm.complete_json(classification_prompt(document.normalized_text, extraction_json), ClassificationResult, CLASSIFICATION_SYSTEM)
        return self.last_response.parsed
class MockClassificationStep(ClassificationStep):
    def run(self, document, extraction=None):
        t=document.normalized_text.lower()
        if "invoice" in t or "amount due" in t: return ClassificationResult(document_type=DocumentType.INVOICE, confidence=.94, reasoning="Invoice markers found.")
        if "agreement" in t or "contract" in t: return ClassificationResult(document_type=DocumentType.CONTRACT, confidence=.92, reasoning="Agreement markers found.")
        if "dear " in t or "regards" in t: return ClassificationResult(document_type=DocumentType.CORRESPONDENCE, confidence=.72, reasoning="Letter markers found.")
        if "report" in t or "quarter" in t: return ClassificationResult(document_type=DocumentType.REPORT, confidence=.68, reasoning="Report markers found.")
        return ClassificationResult(document_type=DocumentType.UNKNOWN, confidence=.45, reasoning="No decisive document markers found.")

class SummarizationStep(ABC):
    @abstractmethod
    def run(self, document: NormalizedDocument, extraction: ExtractionResult, classification: ClassificationResult) -> SummaryResult: ...

class GroqSummarizationStep(SummarizationStep):
    def __init__(self, llm: GroqLLMService | None = None): self.llm=llm or GroqLLMService(); self.last_response: LLMResponse | None=None
    def run(self, document, extraction, classification):
        self.last_response=self.llm.complete_json(summary_prompt(document.normalized_text, extraction.model_dump_json(), classification.model_dump_json()), SummaryResult, SUMMARY_SYSTEM)
        return self.last_response.parsed
class MockSummarizationStep(SummarizationStep):
    def run(self, document, extraction, classification):
        entities=[x.name for x in extraction.people]+[x.name for x in extraction.organizations]
        return SummaryResult(title=f"{classification.document_type.value.title()} summary", overview=document.normalized_text[:240], key_points=[f"Classified as {classification.document_type.value}"], important_entities=entities, important_dates=[x.value for x in extraction.dates], important_amounts=extraction.monetary_amounts, confidence=min(extraction.confidence, classification.confidence))
