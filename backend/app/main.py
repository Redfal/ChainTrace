from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from .core.config import settings
from .db.models import init_db, SessionLocal, TraceRecord
from .db.index import index_trace, index_diagnosis
from .pipeline.models import RawDocument, TraceSummary, TraceStatus, Feedback, FeedbackRequest, EvalCase, EvalRun, RegressionStatus
from .pipeline.pipeline import Pipeline
from .core.exceptions import PipelineError
from .storage.json_traces import JsonTraceRepository
from .storage.diagnoses import DiagnosisRepository
from .storage.feedback import FeedbackRepository
from .storage.evals import EvalCaseRepository
from .storage.regression import RegressionRunRepository
from .observability.stats import finalize_trace
from .services.failure_analyzer import FailureAnalyzer
from .services.feedback_loop import create_eval_case
from .services.regression_runner import RegressionRunner
from .services.analytics import AnalyticsService
@asynccontextmanager
async def lifespan(app): init_db(); yield
app=FastAPI(title="AI Failure Forensics", version=settings.pipeline_version, lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=[settings.frontend_origin],allow_credentials=False,allow_methods=["*"],allow_headers=["*"])
repo=JsonTraceRepository(settings.trace_directory); diagnosis_repo=DiagnosisRepository(); feedback_repo=FeedbackRepository(); eval_repo=EvalCaseRepository(); regression_repo=RegressionRunRepository(); pipeline=Pipeline(); analyzer=FailureAnalyzer(); regression_runner=RegressionRunner(pipeline,eval_repo,repo,regression_repo,index_trace); analytics=AnalyticsService(repo,diagnosis_repo,eval_repo,regression_repo)
init_db()
@app.get("/health")
def health(): return {"status":"ok","service":"ai-failure-forensics"}
@app.get("/api/v1/analytics/summary")
def analytics_summary(): return analytics.summary()
@app.post("/api/v1/pipeline/run")
def run_pipeline(document: RawDocument):
    try:
        trace=pipeline.run(document)
    except PipelineError as exc:
        trace=pipeline.last_trace
        if trace is not None:
            finalize_trace(trace); repo.save_trace(trace); index_trace(trace)
            raise HTTPException(502, detail={"trace_id":str(trace.trace_id),"error":str(exc)}) from exc
        raise HTTPException(502, detail=str(exc)) from exc
    finalize_trace(trace); repo.save_trace(trace); index_trace(trace); return {"trace_id":str(trace.trace_id),"final_output":trace.final_output,"trace_status":trace.status,"summary":trace.summary}
@app.get("/api/v1/traces/{trace_id}")
def get_trace(trace_id: str):
    try: return repo.load_trace(trace_id)
    except Exception as exc: raise HTTPException(404, detail="Trace not found") from exc
@app.get("/api/v1/traces")
def list_traces(status: TraceStatus | None = None, document_type: str | None = None, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
    with SessionLocal() as db:
        query=db.query(TraceRecord)
        if status: query=query.filter(TraceRecord.status == status.value)
        if document_type: query=query.filter(TraceRecord.document_type == document_type)
        rows=query.order_by(TraceRecord.started_at.desc()).offset(offset).limit(limit).all()
        return [TraceSummary(trace_id=x.trace_id,created_at=x.started_at,status=TraceStatus(x.status),document_type=document_type_value(x.document_type),total_latency_ms=x.total_latency_ms or 0,span_count=x.span_count,failed_step_count=x.failed_step_count or 0,degraded_step_count=x.degraded_step_count or 0,average_confidence=x.average_confidence).model_dump(mode="json") for x in rows]

@app.get("/api/v1/traces/{trace_id}/spans/{span_id}")
def get_span(trace_id: str, span_id: str):
    try: trace=repo.load_trace(trace_id)
    except Exception as exc: raise HTTPException(404, detail="Trace not found") from exc
    span=next((item for item in trace.spans if str(item.span_id) == span_id), None)
    if span is None: raise HTTPException(404, detail="Span not found")
    return span

@app.post("/api/v1/traces/{trace_id}/diagnose")
def diagnose_trace(trace_id: str, force: bool = Query(False)):
    try: trace=repo.load_trace(trace_id)
    except Exception as exc: raise HTTPException(404, detail="Trace not found") from exc
    if not force:
        try: return diagnosis_repo.load(trace_id)
        except Exception: pass
    try: diagnosis=analyzer.analyze(trace); diagnosis_repo.save(diagnosis); index_diagnosis(diagnosis); return diagnosis
    except PipelineError as exc: raise HTTPException(502, detail={"error":str(exc),"trace_id":trace_id}) from exc
    except Exception as exc: raise HTTPException(500, detail="Diagnosis could not be persisted") from exc

@app.get("/api/v1/traces/{trace_id}/diagnosis")
def get_diagnosis(trace_id: str):
    try: return diagnosis_repo.load(trace_id)
    except Exception as exc: raise HTTPException(404, detail="Diagnosis not found") from exc

@app.post("/api/v1/traces/{trace_id}/feedback")
def submit_feedback(trace_id: str, request: FeedbackRequest):
    try: trace=repo.load_trace(trace_id)
    except Exception as exc: raise HTTPException(404, detail="Trace not found") from exc
    try: diagnosis=diagnosis_repo.load(trace_id)
    except Exception as exc: raise HTTPException(409, detail="Create a diagnosis before submitting feedback") from exc
    if request.selected_root_cause_step and not any(span.step_name==request.selected_root_cause_step for span in trace.spans):
        raise HTTPException(422, detail="selected_root_cause_step does not match a trace span")
    feedback=Feedback(trace_id=trace.trace_id,diagnosis_confirmed=request.diagnosis_confirmed,selected_root_cause_step=request.selected_root_cause_step,selected_failure_category=request.selected_failure_category,corrected_output=request.corrected_output,comment=request.comment)
    feedback_repo.save(feedback)
    case=create_eval_case(trace,diagnosis,feedback,eval_repo)
    if case:
        feedback.generated_eval_case_id=case.eval_case_id; feedback_repo.save(feedback)
    return feedback

@app.get("/api/v1/traces/{trace_id}/feedback")
def get_feedback(trace_id: str):
    try: return feedback_repo.load(trace_id)
    except Exception as exc: raise HTTPException(404, detail="Feedback not found") from exc

@app.get("/api/v1/evals")
def list_evals(limit: int=Query(50,ge=1,le=100), offset: int=Query(0,ge=0), failure_category: str|None=None, failing_step: str|None=None):
    return [case.model_dump(mode="json") for case in eval_repo.list(limit,offset,failure_category,failing_step)]

@app.get("/api/v1/evals/regression/runs")
def list_regression_runs(limit: int=Query(50,ge=1,le=100), offset: int=Query(0,ge=0)):
    return [run.model_dump(mode="json") for run in regression_repo.list(limit,offset)]

@app.post("/api/v1/evals/regression/run")
def run_regression(failure_category: str|None=None, failing_step: str|None=None):
    cases=eval_repo.list(limit=10000,failure_category=failure_category,failing_step=failing_step)
    try: return regression_runner.run(cases)
    except Exception as exc: raise HTTPException(500, detail="Regression run could not be completed") from exc

@app.get("/api/v1/evals/regression/runs/{run_id}")
def get_regression_run(run_id: str):
    try: return regression_repo.load(run_id)
    except Exception as exc: raise HTTPException(404, detail="Regression run not found") from exc

@app.get("/api/v1/evals/{eval_case_id}")
def get_eval(eval_case_id: str):
    try: return eval_repo.load(eval_case_id)
    except Exception as exc: raise HTTPException(404, detail="Evaluation case not found") from exc

def document_type_value(value: str | None):
    if value is None: return None
    from .pipeline.models import DocumentType
    try: return DocumentType(value)
    except ValueError: return None
