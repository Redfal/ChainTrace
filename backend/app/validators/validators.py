from ..pipeline.models import *
def extraction_grounding(source: str, result: ExtractionResult) -> list[ValidationResult]:
    checks=[]
    items=[("people",x.name) for x in result.people]+[("organizations",x.name) for x in result.organizations]+[("dates",x.value) for x in result.dates]+[("monetary_amounts",x.text or f"{x.currency} {x.amount:g}") for x in result.monetary_amounts]
    unsupported=[f"{kind}: {value}" for kind,value in items if value.lower() not in source.lower()]
    return [ValidationResult(validator_name="extraction_grounding", passed=not unsupported, score=0 if unsupported else 1, message="All extracted entities are grounded." if not unsupported else "Unsupported extracted values found.", evidence=unsupported, details={"unsupported_entities": unsupported}, severity=Severity.WARNING if unsupported else Severity.INFO)]
def currency_consistency(source: str, result: ExtractionResult) -> ValidationResult:
    bad=[x.text or f"{x.currency} {x.amount:g}" for x in result.monetary_amounts if x.currency.lower() not in source.lower()]
    currencies=sorted({x.currency for x in result.monetary_amounts})
    return ValidationResult(validator_name="currency_consistency", passed=not bad, score=0 if bad else 1, message="Currencies are present in source." if not bad else "Currency not found near the extracted amount.", evidence=bad, details={"currencies": currencies, "unsupported_amounts": bad}, severity=Severity.WARNING if bad else Severity.INFO)
def classification_confidence(result: ClassificationResult, threshold: float=.65) -> ValidationResult:
    passed=result.confidence>=threshold
    return ValidationResult(validator_name="classification_confidence", passed=passed, score=result.confidence, message="Classification confidence is acceptable." if passed else f"Confidence {result.confidence:.2f} is below {threshold:.2f}.", details={"threshold": threshold, "confidence": result.confidence}, severity=Severity.INFO if passed else Severity.WARNING)
