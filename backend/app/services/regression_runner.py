import json
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4
from ..pipeline.models import *
from ..pipeline.pipeline import Pipeline
from ..storage.evals import EvalCaseRepository
from ..storage.json_traces import JsonTraceRepository
from ..storage.regression import RegressionRunRepository

class RegressionRunner:
    def __init__(self, pipeline: Pipeline, cases: EvalCaseRepository | None = None, traces: JsonTraceRepository | None = None, runs: RegressionRunRepository | None = None, indexer=None):
        self.pipeline=pipeline; self.cases=cases or EvalCaseRepository(); self.traces=traces; self.runs=runs or RegressionRunRepository(); self.indexer=indexer

    def run(self, cases: list[EvalCase] | None = None) -> EvalRun:
        started=datetime.now(timezone.utc); selected=cases if cases is not None else self.cases.list(limit=10000); results=[]
        for case in selected: results.append(self._run_case(case))
        run=EvalRun(run_id=uuid4(),pipeline_version=self.pipeline.version,started_at=started,completed_at=datetime.now(timezone.utc),total_cases=len(results),fixed=sum(r.status==RegressionStatus.FIXED for r in results),still_failing=sum(r.status==RegressionStatus.STILL_FAILING for r in results),indeterminate=sum(r.status==RegressionStatus.INDETERMINATE for r in results),execution_errors=sum(r.status==RegressionStatus.EXECUTION_ERROR for r in results),results=results)
        self.runs.save(run); return run

    def _run_case(self, case: EvalCase) -> RegressionResult:
        try: trace=self.pipeline.run(case.original_input)
        except Exception as exc: return RegressionResult(eval_case_id=case.eval_case_id,status=RegressionStatus.EXECUTION_ERROR,previous_failure_category=case.failure_category,reason=f"Pipeline execution failed: {type(exc).__name__}: {exc}")
        if self.traces:
            self.traces.save_trace(trace)
            if self.indexer: self.indexer(trace)
        current=next((span for span in trace.spans if span.step_name==case.failing_step),None)
        if current is None: return RegressionResult(eval_case_id=case.eval_case_id,status=RegressionStatus.STILL_FAILING,current_trace_id=trace.trace_id,previous_failure_category=case.failure_category,reason=f"The expected failing step {case.failing_step} was not produced.")
        if case.expected_output is None: return RegressionResult(eval_case_id=case.eval_case_id,status=RegressionStatus.INDETERMINATE,current_trace_id=trace.trace_id,previous_failure_category=case.failure_category,reason="No corrected expected output was supplied.")
        matched=_expected_values_present(case.expected_output,current.serialized_output)
        return RegressionResult(eval_case_id=case.eval_case_id,status=RegressionStatus.FIXED if matched else RegressionStatus.STILL_FAILING,current_trace_id=trace.trace_id,previous_failure_category=case.failure_category,reason="Expected corrected information is present in the current output." if matched else "The current output still does not contain the expected corrected information.")

def _expected_values_present(expected: Any, actual: Any) -> bool:
    actual_text=json.dumps(actual,ensure_ascii=False,default=str).lower(); values=list(_values(expected))
    return bool(values) and all(_value_present(value,actual_text) for value in values)

def _values(value: Any):
    if isinstance(value,dict):
        for child in value.values(): yield from _values(child)
    elif isinstance(value,list):
        for child in value: yield from _values(child)
    elif isinstance(value,(str,int,float)) and str(value).strip(): yield str(value)

def _value_present(value: str, actual_text: str) -> bool:
    value=value.lower().strip()
    if value in actual_text: return True
    numeric="".join(char for char in value if char.isdigit() or char==".")
    actual_numeric="".join(char for char in actual_text if char.isdigit() or char==".")
    return bool(numeric) and numeric in actual_numeric
