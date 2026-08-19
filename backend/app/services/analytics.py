from collections import Counter
from datetime import datetime, timezone
from ..pipeline.models import TraceStatus
from ..storage.diagnoses import DiagnosisRepository
from ..storage.evals import EvalCaseRepository
from ..storage.json_traces import JsonTraceRepository
from ..storage.regression import RegressionRunRepository

class AnalyticsService:
    def __init__(self, traces=None, diagnoses=None, evals=None, regression_runs=None):
        self.traces=traces or JsonTraceRepository(); self.diagnoses=diagnoses or DiagnosisRepository(); self.evals=evals or EvalCaseRepository(); self.regression_runs=regression_runs or RegressionRunRepository()
    def summary(self):
        loaded=[]
        for trace_id in self.traces.list_trace_ids():
            try: loaded.append(self.traces.load_trace(trace_id))
            except Exception: continue
        statuses=Counter(trace.status.value for trace in loaded); problematic=Counter(); categories=Counter(); daily=Counter()
        for trace in loaded:
            daily[trace.started_at.date().isoformat()]+=1
            for span in trace.spans:
                if span.status.value in {"degraded","failure"}: problematic[span.step_name]+=1
        for diagnosis_file in self.diagnoses.directory.glob("*.json"):
            try: categories[self.diagnoses.load(diagnosis_file.stem).failure_category.value]+=1
            except Exception: pass
        runs=self.regression_runs.list(limit=10000); latest=runs[0] if runs else None
        latest_regression=None
        if latest:
            latest_regression={"run_id":str(latest.run_id),"total":latest.total_cases,"fixed":latest.fixed,"still_failing":latest.still_failing,"indeterminate":latest.indeterminate,"execution_errors":latest.execution_errors,"fix_rate":round(latest.fixed/latest.total_cases,4) if latest.total_cases else 0}
        return {"traces":{"total":len(loaded),"success":statuses[TraceStatus.SUCCESS.value],"degraded":statuses[TraceStatus.DEGRADED.value],"failure":statuses[TraceStatus.FAILURE.value]},"failure_categories":dict(categories),"problematic_steps":dict(problematic),"eval_cases":len(self.evals.list(limit=100000)),"latest_regression":latest_regression,"trace_counts_by_day":[{"date":date,"count":count} for date,count in sorted(daily.items())],"regression_trend":[{"run_id":str(run.run_id),"pipeline_version":run.pipeline_version,"fix_rate":round(run.fixed/run.total_cases,4) if run.total_cases else 0} for run in reversed(runs)]}
