"""Two-day live verification with a dedicated Kafka topic, group and PostgreSQL run."""

import argparse
import base64
import json
import logging
import subprocess
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from time import monotonic
from uuid import uuid4

import httpx
import numpy as np
import pandas as pd
import psycopg
from confluent_kafka import Consumer, KafkaException
from streamlit.testing.v1 import AppTest

from dashboard import api_client
from salesforecast import database
from salesforecast import repository as repo
from salesforecast.config import ROOT, Settings
from salesforecast.forecast_service import service
from salesforecast.streaming.consumer import process, subscribe
from salesforecast.streaming.producer import ensure_topic, events, publish, reserved
from scripts.initialize_simulation import initialize

log = logging.getLogger(__name__)
PAIR = {"store_nbr": 1, "family": "GROCERY I"}


def require(condition: bool, check: str) -> None:
    if not condition:
        raise AssertionError(check)


def transfer(cfg: Settings, consumer: Consumer, batch: list) -> None:
    remaining = publish(cfg, iter(batch))
    deadline = monotonic() + 45
    while remaining and monotonic() < deadline:
        messages = consumer.consume(remaining, timeout=1)
        if messages:
            process(consumer, messages, service())
            remaining -= len(messages)
    require(remaining == 0, "Kafka consumption timeout")


def dashboard_check(run: str, origin: date, predicted: list, observed: float) -> None:
    previous = api_client.RUN
    try:
        api_client.RUN = run
        app = AppTest.from_file(str(ROOT / "dashboard/app.py"), default_timeout=60).run()
        require(not app.exception and not app.error, "Streamlit execution")
        require(app.selectbox[2].value == origin, "Streamlit origin")
        table = app.dataframe[0].value
        require(
            len(table) == 15
            and table.iloc[0]["Date"] == (origin + timedelta(days=1)).strftime("%d/%m/%Y"),
            "Streamlit dates",
        )
        np.testing.assert_allclose(table["Quantité prédite"], [r["predicted_sales"] for r in predicted])
        chart = json.loads(app.get("plotly_chart")[0].proto.spec)
        actual = chart["data"][0]["y"]
        if isinstance(actual, dict):
            actual = np.frombuffer(base64.b64decode(actual["bdata"]), dtype=actual["dtype"])
        require(float(actual[-1]) == observed, "Streamlit historical sales")
    finally:
        api_client.RUN = previous


def compare_export(cfg: Settings, run: str, origin: date) -> dict:
    path = cfg.model_path.parent / "test_predictions.csv"
    if not path.is_file():
        return {"checked": False, "reason": "Sprint 1 export absent"}
    reference = pd.read_csv(path)
    reference = reference[reference.origin == str(origin)]
    if reference.empty:
        return {"checked": False, "reason": "No matching test origin"}
    with database.connect() as conn:
        result = pd.DataFrame(
            repo.rows(
                conn,
                """SELECT store_nbr,family,horizon,predicted_sales
            FROM replay.forecasts WHERE simulation_id=%s AND forecast_origin=%s""",
                run,
                origin,
            )
        )
    joined = result.merge(reference, validate="1:1")
    require(len(joined) == len(result) == len(reference) == 26730, "Sprint 1 row coverage")
    gap = (joined.lightgbm - joined.predicted_sales).abs().max()
    require(gap < 1e-9, "Sprint 1 parity")
    return {"checked": True, "rows": len(joined), "max_absolute_difference": float(gap)}


def stored_sales(run: str) -> int:
    with database.connect() as conn:
        return conn.execute(
            "SELECT count(*) FROM replay.observations WHERE simulation_id=%s", (run,)
        ).fetchone()[0]


def replay_first_day(
    cfg: Settings, consumer: Consumer, batch: list, report: dict, client: httpx.Client
) -> None:
    run = cfg.simulation_run_id
    transfer(cfg, consumer, batch[:-1])
    response = client.get("/api/v1/simulation/status", params={"simulation_id": run})
    response.raise_for_status()
    partial = response.json()
    require(
        partial["inserted"] == 1781
        and partial["available_date"] == str(cfg.simulation_start_date - timedelta(days=1)),
        "Incomplete day advanced",
    )
    report["partial_day"] = partial
    transfer(cfg, consumer, batch[-1:])
    before = stored_sales(run)
    transfer(cfg, consumer, batch)
    after = stored_sales(run)
    require(before == after == 1782, "Duplicate rows")
    report["republication"] = {"before": before, "after": after}


def fetch(client: httpx.Client, run: str, path: str, **params):
    response = client.get("/api/v1/" + path, params={"simulation_id": run, **params})
    response.raise_for_status()
    return response.json()


def check_origin(
    cfg: Settings,
    client: httpx.Client,
    batch: list,
    step: int,
    previous: float | None,
    original: list | None,
    report: dict,
) -> tuple[float, list]:
    engine = service()
    run = cfg.simulation_run_id
    day = cfg.simulation_start_date + timedelta(days=step - 1)
    state = fetch(client, run, "simulation/status")
    require(state["available_date"] == str(day) and state["inserted"] == step * 1782, "Closure")
    require(state["duplicates"] == (1782 if step else 0) and not state["rejected"], "Counters")
    future = str(day + timedelta(days=1))
    response = client.get(
        "/api/v1/sales/history",
        params={"simulation_id": run, **PAIR, "start_date": future, "end_date": future},
    )
    require(response.status_code == 409, "Future visible")
    sale = fetch(client, run, "sales/history", **PAIR, start_date=day, end_date=day)[0]["sales"]
    if batch:
        source = next(s for s in batch if s.store_nbr == 1 and s.family == PAIR["family"])
        require(source.sales == sale, "Sale does not match train.csv")
    with database.connect() as conn:
        frame = engine.features(repo.window(conn, run, day), day, 1782)
        feature = frame[(frame.store_nbr == 1) & (frame.family == PAIR["family"])].iloc[0]
        require(feature.sales_current == np.float32(sale), "Feature mismatch")
        if previous is not None:
            require(feature.lag_1 == np.float32(previous), "Lag mismatch")
    post = client.post(
        "/api/v1/forecasts/generate",
        json={"simulation_id": run, "forecast_origin": str(day)},
    )
    require(post.status_code == 200 and not post.json()["created"], "Idempotent POST")
    forecast = fetch(client, run, "forecasts", **PAIR, forecast_origin=day)
    require(
        len(forecast) == 15
        and all(
            row["horizon"] == i
            and row["target_date"] == str(day + timedelta(days=i))
            and row["model_version"] == engine.version
            and row["predicted_sales"] >= 0
            for i, row in enumerate(forecast, 1)
        ),
        "Forecast horizons",
    )
    if original is not None:
        require(
            original
            == fetch(
                client,
                run,
                "forecasts",
                **PAIR,
                forecast_origin=cfg.simulation_start_date - timedelta(days=1),
            ),
            "Historical forecasts overwritten",
        )
    dashboard_check(run, day, forecast, sale)
    report["days"].append(
        {
            "status": state,
            "future_http": response.status_code,
            "observed": sale,
            "sales_current": float(feature.sales_current),
            "lag_1": float(feature.lag_1),
            "first_target": forecast[0]["target_date"],
            "last_target": forecast[-1]["target_date"],
            "predicted_total": sum(r["predicted_sales"] for r in forecast),
            "horizons": len(forecast),
            "streamlit": "origin, chart and forecast table verified",
            "post_http": post.status_code,
        }
    )
    log.info(
        "origin=%s sales=%s count=%s duplicates=%s dashboard=OK",
        day,
        sale,
        state["inserted"],
        state["duplicates"],
    )
    return sale, forecast


def verify(report: dict) -> None:
    run = "check-" + uuid4().hex[:12]
    cfg = Settings(
        simulation_run_id=run, kafka_sales_topic="sales.verify." + run, kafka_consumer_group=run
    )
    first = cfg.simulation_start_date
    require(first < cfg.simulation_end_date, "At least two replay days required")
    report.update(simulation_id=run, topic=cfg.kafka_sales_topic, pair=PAIR, days=[])
    engine = service()
    report["model_version"] = engine.version
    with database.connect() as conn:
        report["postgres"] = conn.execute("SHOW server_version").fetchone()[0]
    ensure_topic(cfg)
    report["kafka"] = "topic created"
    initial = initialize(cfg, engine)
    require(initial["created"] and initial["rows"] == 26730, "Initial forecasts")
    report["sprint1_parity"] = compare_export(cfg, run, first - timedelta(days=1))
    data = reserved(cfg)
    consumer = subscribe(cfg)
    try:
        with httpx.Client(base_url=cfg.api_base_url, timeout=30) as client:
            for path in ["/health", "/docs", "/ready", "/openapi.json"]:
                client.get(path, params={"simulation_id": run}).raise_for_status()
            require(
                len(fetch(client, run, "stores")) == 54 and len(fetch(client, run, "families")) == 33,
                "Catalog",
            )
            report["http"] = "health, ready, docs, OpenAPI, stores and families OK"
            previous, original = None, None
            for step in range(3):
                day = first + timedelta(days=step - 1)
                batch = []
                if step:
                    batch = list(events(data, run, day, 1782))
                    if step == 1:
                        replay_first_day(cfg, consumer, batch, report, client)
                    else:
                        transfer(cfg, consumer, batch)
                previous, forecast = check_origin(cfg, client, batch, step, previous, original, report)
                if step == 0:
                    original = forecast
            with database.connect() as conn:
                total = conn.execute(
                    "SELECT count(*) FROM replay.forecasts WHERE simulation_id=%s", (run,)
                ).fetchone()[0]
            require(total == 3 * 26730, "Forecast retention")
            report["retained_predictions"] = total
    finally:
        consumer.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("outputs/verification_sprint2.json"))
    path = parser.parse_args().output
    Settings().configure_logging()
    logging.getLogger("httpx").setLevel(logging.WARNING)
    report = {
        "verified_at": datetime.now(UTC).isoformat(),
        "success": False,
        "revision": subprocess.run(
            ["git", "rev-parse", "HEAD"], check=False, capture_output=True, text=True
        ).stdout.strip(),
        "dirty": bool(
            subprocess.run(["git", "status", "--porcelain"], check=False, capture_output=True).stdout
        ),
    }
    try:
        verify(report)
        report["success"] = True
    except (
        AssertionError,
        RuntimeError,
        LookupError,
        ValueError,
        OSError,
        psycopg.Error,
        KafkaException,
        httpx.HTTPError,
    ) as error:
        report["failure"] = type(error).__name__
        if isinstance(error, AssertionError):
            report["check"] = str(error)[:250]
        log.error("Échec de vérification %s %s", report["failure"], report.get("check", ""))
        raise SystemExit(1) from None
    finally:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
        log.info("Rapport %s · success=%s", path, report["success"])


if __name__ == "__main__":
    main()
