# Architecture

AI Failure Forensics is an educational backend for observing multi-step document pipelines and preserving evidence for later failure analysis.

```mermaid
flowchart LR
  UI[React Frontend] --> API[FastAPI]
  API --> P[Pipeline]
  P --> I[Intake]
  P --> E[Extraction]
  P --> C[Classification]
  P --> S[Summarization]
  P --> T[Custom Trace + Spans]
  T --> J[JSON Trace Files]
  T --> DB[SQLite Metadata Index]
  E --> V[Deterministic Validators]
  T --> F[Failure Forensics]
  F --> D[Diagnosis JSON]
  F -. optional semantic judge .-> G[Groq Judge]
  D --> H[Human Feedback]
  H --> EVAL[Eval Cases]
  EVAL --> REG[Regression Runner]
  REG --> RUNS[Regression Run JSON]
  API --> A[Analytics Service]
  T -. optional standardized spans .-> O[OpenTelemetry]
```

The custom trace is primary for AI-specific fields: prompts, model responses, confidence, validation evidence, and evaluation metadata. OpenTelemetry is a thin optional adapter for distributed tracing interoperability. SQLite indexes searchable metadata while indented JSON preserves the complete trace. Intake is deterministic; the other three production steps call Groq through the reusable LLM service. Mock implementations remain available for tests.

Each span is `success`, `degraded`, or `failure`. A completed step with low confidence or a failed deterministic validator is degraded; provider errors, malformed responses, and exceptions are failures. Trace status is derived centrally: any failure wins, then any degraded span, otherwise success. A compact summary stores document type, total latency, average confidence, and span counts for list APIs and future UI use.

The JSON file contains the complete trace, including span inputs/outputs and validation evidence. SQLite indexes trace ID, timestamp, status, document type, total latency, average confidence, and status counts. The API exposes paginated summaries, filters, complete trace retrieval, and individual span retrieval.

Task 3 adds an explicit forensics flow: load an existing trace, collect deterministic failures, judge only unresolved semantic steps, order step-quality evaluations, choose the earliest meaningful quality drop, and inspect later outputs for propagation. The result is a separate `FailureDiagnosis` containing typed evidence, propagation items, step evaluations, category, and diagnosis confidence. `POST /api/v1/traces/{trace_id}/diagnose` creates it and `GET /api/v1/traces/{trace_id}/diagnosis` retrieves it. This is evidence-based diagnosis; it does not implement human confirmation or evaluation generation.

Task 4 adds the human/evaluation loop. `POST /api/v1/traces/{trace_id}/feedback` records confirmation or an override without modifying the diagnosis. When a confirmed or overridden root cause and category are available, the service creates one active `EvalCase` per source trace. Corrected output is stored as expected output when supplied; it is never invented. The regression runner reruns stored cases against the current injectable pipeline and records `fixed`, `still_failing`, `indeterminate`, or `execution_error` results in a separate regression-run JSON file. Deterministic structured comparison is used first, so summaries are not compared as whole strings.

Task 5 adds the React dashboard and analytics layer. Dashboard, Run Pipeline, Traces, Evaluations, and Regression views all call a centralized frontend API client. The trace explorer presents the ordered span chain and expandable evidence; diagnosis feedback creates eval cases; regression history shows fixed versus still-failing cases. `GET /api/v1/analytics/summary` aggregates persisted traces, diagnoses, eval cases, and regression runs without loading full records into the browser.
