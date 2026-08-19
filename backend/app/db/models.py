from datetime import datetime
from sqlalchemy import JSON, DateTime, Float, Integer, String, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from ..core.config import settings
class Base(DeclarativeBase): pass
class TraceRecord(Base):
    __tablename__="traces"; trace_id: Mapped[str]=mapped_column(String,primary_key=True); document_id: Mapped[str]=mapped_column(String,index=True); started_at: Mapped[datetime]=mapped_column(DateTime); status: Mapped[str]=mapped_column(String,index=True); pipeline_version: Mapped[str]=mapped_column(String); span_count: Mapped[int]=mapped_column(Integer); document_type: Mapped[str|None]=mapped_column(String,index=True,nullable=True); total_latency_ms: Mapped[float]=mapped_column(Float,default=0); average_confidence: Mapped[float|None]=mapped_column(Float,nullable=True); failed_step_count: Mapped[int]=mapped_column(Integer,default=0); degraded_step_count: Mapped[int]=mapped_column(Integer,default=0)
class SpanRecord(Base):
    __tablename__="spans"; span_id: Mapped[str]=mapped_column(String,primary_key=True); trace_id: Mapped[str]=mapped_column(String,index=True); step_name: Mapped[str]=mapped_column(String); step_index: Mapped[int]=mapped_column(Integer); status: Mapped[str]=mapped_column(String); confidence: Mapped[float|None]=mapped_column(Float); latency_ms: Mapped[float|None]=mapped_column(Float); payload: Mapped[dict]=mapped_column(JSON,default=dict)
class FeedbackRecord(Base):
    __tablename__="feedback"; feedback_id: Mapped[str]=mapped_column(String,primary_key=True); trace_id: Mapped[str]=mapped_column(String,index=True); label: Mapped[str]=mapped_column(String); created_at: Mapped[datetime]=mapped_column(DateTime)
class EvalCaseRecord(Base):
    __tablename__="eval_cases"; eval_id: Mapped[str]=mapped_column(String,primary_key=True); source_trace_id: Mapped[str]=mapped_column(String); failing_step: Mapped[str]=mapped_column(String); failure_type: Mapped[str]=mapped_column(String)
class EvalRunRecord(Base):
    __tablename__="eval_runs"; eval_run_id: Mapped[str]=mapped_column(String,primary_key=True); pipeline_version: Mapped[str]=mapped_column(String); started_at: Mapped[datetime]=mapped_column(DateTime); completed_at: Mapped[datetime|None]=mapped_column(DateTime); total_cases: Mapped[int]=mapped_column(Integer); passed: Mapped[int]=mapped_column(Integer); failed: Mapped[int]=mapped_column(Integer); pass_rate: Mapped[float]=mapped_column(Float)
class DiagnosisRecord(Base):
    __tablename__="diagnoses"; diagnosis_id: Mapped[str]=mapped_column(String,primary_key=True); trace_id: Mapped[str]=mapped_column(String,index=True,unique=True); root_cause_step: Mapped[str|None]=mapped_column(String,index=True,nullable=True); failure_category: Mapped[str]=mapped_column(String,index=True); diagnosis_confidence: Mapped[float]=mapped_column(Float); diagnosed_at: Mapped[datetime]=mapped_column(DateTime)
engine=create_engine(settings.database_url, connect_args={"check_same_thread":False} if settings.database_url.startswith("sqlite") else {})
SessionLocal=sessionmaker(bind=engine)
def init_db():
    Base.metadata.create_all(engine)
    # Keep local SQLite upgrades safe for developers who already ran Task 1.
    columns={"document_type":"VARCHAR", "total_latency_ms":"FLOAT", "average_confidence":"FLOAT", "failed_step_count":"INTEGER", "degraded_step_count":"INTEGER"}
    existing={column["name"] for column in inspect(engine).get_columns("traces")}
    with engine.begin() as connection:
        for name, sql_type in columns.items():
            if name not in existing: connection.execute(text(f"ALTER TABLE traces ADD COLUMN {name} {sql_type}"))
