# Failure taxonomy

| Category | Definition | Example | Deterministic? | LLM judge |
|---|---|---|---|---|
| EXTRACTION_HALLUCINATION | Extracted fact is unsupported by source | Invented person | Often | Optional |
| MISCLASSIFICATION | Wrong document type | Invoice called report | Sometimes | Often |
| PROPAGATION_ERROR | A bad earlier value contaminates later steps | Fake entity in summary | Partly | Useful |
| PROMPT_FAILURE | Prompt causes an avoidable bad response | Missing required field instruction | Rarely | Likely |
| CONTEXT_LOSS | Required context is omitted between steps | Currency dropped | Sometimes | Useful |
| SCHEMA_FAILURE | Output violates a contract | Invalid enum | Yes | No |
| MODEL_ERROR | Provider or model execution failure | Timeout | Yes | No |
| UNKNOWN | Cause is not yet determined | Unexplained degradation | No | Likely |
