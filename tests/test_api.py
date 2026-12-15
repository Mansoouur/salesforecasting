from unittest.mock import Mock

import psycopg
import pytest
from fastapi.testclient import TestClient

from salesforecast.api import main
from salesforecast.forecast_service import ModelUnavailable

client = TestClient(main.app)
PAIR = {"store_nbr": 1, "family": "GROCERY I"}
BODY = {"simulation_id": "test", "forecast_origin": "2017-07-01"}


def test_liveness_and_swagger():
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/docs").is_success
    assert len(client.get("/openapi.json").json()["paths"]) == 8


def test_database_unavailable(monkeypatch):
    monkeypatch.setattr(main.database, "connect", Mock(side_effect=psycopg.OperationalError("secret")))
    response = client.get("/ready")
    assert response.status_code == 503 and "secret" not in response.text
    assert client.get("/health").is_success


@pytest.fixture
def no_database():
    main.app.dependency_overrides[main.connection] = lambda: None
    yield
    main.app.dependency_overrides.clear()


def test_model_unavailable(no_database, monkeypatch):
    monkeypatch.setattr(main, "service", Mock(side_effect=ModelUnavailable("private")))
    for result in (client.get("/ready"), client.post("/api/v1/forecasts/generate", json=BODY)):
        assert result.status_code == 503 and "private" not in result.text


@pytest.mark.parametrize("start,end", [("2017-02-30", "2017-07-01"), ("2017-07-01", "2017-06-30")])
def test_invalid_dates(no_database, start, end):
    assert (
        client.get(
            "/api/v1/sales/history", params={**PAIR, "start_date": start, "end_date": end}
        ).status_code
        == 422
    )


def test_catalog_and_generation(run):
    params = {"simulation_id": run}
    assert len(client.get("/api/v1/stores", params=params).json()) == 54
    assert PAIR["family"] in client.get("/api/v1/families", params=params).json()
    assert client.get("/ready", params=params).is_success
    body = {**BODY, **params}
    response = client.post("/api/v1/forecasts/generate", json=body)
    assert response.status_code == 200 and not response.json()["created"]
    data = client.get("/api/v1/forecasts", params={**body, **PAIR}).json()
    assert [r["horizon"] for r in data] == list(range(1, 16))
    assert (
        client.post(
            "/api/v1/forecasts/generate", json={**body, "forecast_origin": "2017-07-02"}
        ).status_code
        == 409
    )


@pytest.mark.parametrize(
    "pair,day,code",
    [
        (PAIR, "2017-07-01", 200),
        (PAIR, "2017-07-02", 409),
        ({**PAIR, "store_nbr": 999}, "2017-07-01", 404),
        ({**PAIR, "family": "NO SUCH FAMILY"}, "2017-07-01", 404),
    ],
)
def test_history(run, pair, day, code):
    response = client.get(
        "/api/v1/sales/history",
        params={**pair, "start_date": day, "end_date": day, "simulation_id": run},
    )
    assert response.status_code == code
    if code == 200:
        assert response.json()[0]["date"] == day


def test_generate_new_origin_inside_rollback(run):
    from salesforecast import database

    with database.connect() as conn, conn.transaction(force_rollback=True):
        conn.execute("DELETE FROM replay.forecasts WHERE simulation_id=%s", (run,))
        main.app.dependency_overrides[main.connection] = lambda: conn
        try:
            for expected in (201, 200):
                response = client.post("/api/v1/forecasts/generate", json={**BODY, "simulation_id": run})
                assert response.status_code == expected
                assert response.json()["rows"] == 26730
        finally:
            main.app.dependency_overrides.clear()
