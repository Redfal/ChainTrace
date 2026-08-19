# AI Failure Forensics

AI Failure Forensics is an observability and root-cause analysis system for multi-step LLM pipelines. It answers a practical engineering question: when the final AI output is wrong, which intermediate step introduced the failure?

```text
Trace every step → diagnose root cause → human confirms → create eval → run regression
```

## What is included

- Groq-powered extraction, classification, and summarization with deterministic intake
- Typed Pydantic contracts and structured JSON model responses
- Trace/span observability with latency, confidence, validators, prompts, outputs, and errors
- Evidence-first failure diagnosis with optional Groq semantic judging
- Human confirmation/override and corrected output capture
- Evaluation case generation from confirmed failures
- Regression runner with fixed, still-failing, indeterminate, and execution-error results
- React + TypeScript observability dashboard
- Analytics summary for trace health, failure categories, problematic steps, and regression fix rate

## Architecture

```mermaid
flowchart LR
  UI[React dashboard] --> API[FastAPI]
  API --> P[AI pipeline]
  P --> G[Groq]
  P --> T[Trace + spans]
  T --> J[data/traces JSON]
  T --> F[Failure analyzer]
  F --> D[Diagnosis JSON]
  D --> H[Human feedback]
  H --> E[Eval cases]
  E --> R[Regression runner]
  R --> RR[Regression run JSON]
  API --> A[Analytics service]
```

The backend keeps Trace, Diagnosis, Feedback, Eval Case, and Regression Run as separate artifacts. SQLite indexes trace metadata; complete payloads remain inspectable JSON files.

## Local setup

### Backend

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env
```

Set a real Groq key in `.env` for live pipeline execution:

```env
GROQ_API_KEY=your_key
GROQ_MODEL=openai/gpt-oss-120b
FRONTEND_ORIGIN=http://localhost:5173
```

Start the API:

```powershell
uvicorn backend.app.main:app --reload
```

### Frontend

```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
```

Open http://localhost:5173. The frontend uses `VITE_API_BASE_URL` and defaults to `http://localhost:8000`.

## API overview

```text
GET  /health
POST /api/v1/pipeline/run
GET  /api/v1/traces
GET  /api/v1/traces/{trace_id}
POST /api/v1/traces/{trace_id}/diagnose
GET  /api/v1/traces/{trace_id}/diagnosis
POST /api/v1/traces/{trace_id}/feedback
GET  /api/v1/traces/{trace_id}/feedback
GET  /api/v1/evals
GET  /api/v1/evals/{eval_case_id}
POST /api/v1/evals/regression/run
GET  /api/v1/evals/regression/runs
GET  /api/v1/evals/regression/runs/{run_id}
GET  /api/v1/analytics/summary
```

## Portfolio demo flow

1. Open **Run Pipeline** and choose **Hallucination fixture** or **Multi-currency invoice**.
2. Run the document and open the generated trace.
3. Click a span to inspect input, output, confidence, validators, prompts, and token usage.
4. Click **Diagnose failure**.
5. Review the root cause, evidence, propagation, and step-quality evaluations.
6. Confirm or override the diagnosis and provide corrected JSON such as `{ "amounts": ["$10,500"] }`.
7. Open **Evaluations** to inspect the generated case.
8. Open **Regression** and run the known-failure suite.
9. Return to **Dashboard** to see actual trace health and fix-rate metrics.

Fictional sample documents are in `sample_data/`.

## Testing

Backend tests do not call Groq:

```powershell
pytest
```

Frontend production build:

```powershell
cd frontend
npm run build
```

Live Groq testing is optional and requires `GROQ_API_KEY`; no key is committed or exposed in traces.

## Scope

This is a portfolio/local-development system. It intentionally excludes authentication, multi-user workflows, scheduled jobs, cloud deployment, PostgreSQL, Redis, queues, frontend analytics charts beyond lightweight summaries, and production secrets management.
