"""Deterministic inputs used by future backward-trace diagnosis tests."""
from backend.app.pipeline.models import *

EXTRACTION_HALLUCINATION_SOURCE = "Agreement between Acme Corp and Beta Ltd."
EXTRACTION_HALLUCINATION = ExtractionResult(
    organizations=[OrganizationEntity(name="Acme Corp"), OrganizationEntity(name="Beta Ltd")],
    people=[PersonEntity(name="John Smith")], confidence=0.8,
)

CURRENCY_SOURCE = "Invoice contains USD 100.00 and EUR 90.00."
CURRENCY_EXTRACTION = ExtractionResult(
    monetary_amounts=[MonetaryAmount(amount=100, currency="USD", text="USD 100.00"), MonetaryAmount(amount=90, currency="EUR", text="EUR 90.00")], confidence=0.9,
)

AMBIGUOUS_CLASSIFICATION = ClassificationResult(
    document_type=DocumentType.REPORT, confidence=0.5, reasoning="Could be a report or correspondence."
)

PROPAGATED_WRONG_ENTITY = {
    "unsupported_entity": "John Smith",
    "failing_step": "extraction",
    "downstream_step": "summarization",
}
