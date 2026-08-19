import json
from pathlib import Path
from uuid import UUID
from ..core.exceptions import TraceStorageError
from ..pipeline.models import EvalRun

class RegressionRunRepository:
    def __init__(self, directory="data/regression_runs"):
        self.directory=Path(directory); self.directory.mkdir(parents=True, exist_ok=True)
    def save(self, run: EvalRun) -> None:
        try: (self.directory/f"{run.run_id}.json").write_text(json.dumps(run.model_dump(mode="json"),indent=2),encoding="utf-8")
        except OSError as exc: raise TraceStorageError(str(exc)) from exc
    def load(self, run_id: UUID | str) -> EvalRun:
        try: return EvalRun.model_validate_json((self.directory/f"{run_id}.json").read_text(encoding="utf-8"))
        except OSError as exc: raise TraceStorageError(str(exc)) from exc
    def list(self, limit=50, offset=0) -> list[EvalRun]:
        runs=[]
        for path in sorted(self.directory.glob("*.json"), key=lambda item:item.stat().st_mtime, reverse=True):
            try: runs.append(self.load(path.stem))
            except Exception: continue
        return runs[offset:offset+limit]
