import json
from pathlib import Path
from uuid import UUID
from ..core.exceptions import TraceStorageError
from ..pipeline.models import FailureDiagnosis

class DiagnosisRepository:
    def __init__(self, directory="data/diagnoses"):
        self.directory=Path(directory); self.directory.mkdir(parents=True, exist_ok=True)
    def save(self, diagnosis: FailureDiagnosis) -> None:
        try: (self.directory/f"{diagnosis.trace_id}.json").write_text(json.dumps(diagnosis.model_dump(mode="json"),indent=2),encoding="utf-8")
        except OSError as exc: raise TraceStorageError(str(exc)) from exc
    def load(self, trace_id: UUID | str) -> FailureDiagnosis:
        try: return FailureDiagnosis.model_validate_json((self.directory/f"{trace_id}.json").read_text(encoding="utf-8"))
        except OSError as exc: raise TraceStorageError(str(exc)) from exc
