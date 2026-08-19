import json
from pathlib import Path
from uuid import UUID
from ..core.exceptions import TraceStorageError
from ..pipeline.models import Trace
class JsonTraceRepository:
    def __init__(self, directory="data/traces"): self.directory=Path(directory); self.directory.mkdir(parents=True, exist_ok=True)
    def save_trace(self, trace: Trace) -> None:
        try: (self.directory/f"{trace.trace_id}.json").write_text(json.dumps(trace.model_dump(mode="json"), indent=2), encoding="utf-8")
        except OSError as exc: raise TraceStorageError(str(exc)) from exc
    def load_trace(self, trace_id: UUID | str) -> Trace:
        try: return Trace.model_validate_json((self.directory/f"{trace_id}.json").read_text(encoding="utf-8"))
        except OSError as exc: raise TraceStorageError(str(exc)) from exc
    def list_trace_ids(self) -> list[str]: return [p.stem for p in self.directory.glob("*.json")]
