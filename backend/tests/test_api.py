from fastapi.testclient import TestClient
from backend.app.main import app
import backend.app.main as main_module
from backend.app.pipeline.pipeline import Pipeline
from backend.app.pipeline.steps import MockExtractionStep, MockClassificationStep, MockSummarizationStep
client=TestClient(app)
def test_health(): assert client.get("/health").json()["status"]=="ok"
def test_run_and_retrieve():
    main_module.pipeline=Pipeline(extraction_step=MockExtractionStep(), classification_step=MockClassificationStep(), summarization_step=MockSummarizationStep())
    response=client.post("/api/v1/pipeline/run",json={"text":"Invoice: USD 12.00"})
    assert response.status_code==200
    trace_id=response.json()["trace_id"]
    fetched=client.get(f"/api/v1/traces/{trace_id}")
    assert fetched.status_code==200 and len(fetched.json()["spans"])==4
def test_analytics_summary():
    response=client.get("/api/v1/analytics/summary")
    assert response.status_code==200
    assert {"traces","failure_categories","problematic_steps","eval_cases","latest_regression"}.issubset(response.json())
