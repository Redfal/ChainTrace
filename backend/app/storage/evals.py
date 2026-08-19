import json
from pathlib import Path
from uuid import UUID
from ..core.exceptions import TraceStorageError
from ..pipeline.models import EvalCase

class EvalCaseRepository:
    def __init__(self, directory="data/evals"):
        self.directory=Path(directory); self.directory.mkdir(parents=True, exist_ok=True)
    def save(self, case: EvalCase) -> None:
        try: (self.directory/f"{case.eval_case_id}.json").write_text(json.dumps(case.model_dump(mode="json"),indent=2),encoding="utf-8")
        except OSError as exc: raise TraceStorageError(str(exc)) from exc
    def load(self, eval_case_id: UUID | str) -> EvalCase:
        try: return EvalCase.model_validate_json((self.directory/f"{eval_case_id}.json").read_text(encoding="utf-8"))
        except OSError as exc: raise TraceStorageError(str(exc)) from exc
    def list(self, limit=50, offset=0, failure_category=None, failing_step=None) -> list[EvalCase]:
        cases=[]
        for path in sorted(self.directory.glob("*.json"), key=lambda item:item.stat().st_mtime, reverse=True):
            try: case=self.load(path.stem)
            except Exception: continue
            if failure_category and case.failure_category.value != failure_category: continue
            if failing_step and case.failing_step != failing_step: continue
            cases.append(case)
        return cases[offset:offset+limit]
    def find_by_trace(self, trace_id: UUID | str) -> EvalCase | None:
        for case in self.list(limit=10000):
            if str(case.source_trace_id)==str(trace_id) and case.active: return case
        return None
