import os

import pytest

from scripts.verify_sprint2 import verify


@pytest.mark.integration
@pytest.mark.skipif(
    os.getenv("SPRINT2_E2E") != "1",
    reason="Set SPRINT2_E2E=1 with PostgreSQL, Kafka and FastAPI running",
)
def test_live_kafka_postgres_model_api_streamlit():
    report = {}
    verify(report)
    assert report["retained_predictions"] == 80190
    assert report["republication"] == {"before": 1782, "after": 1782}
    assert len(report["days"]) == 3
