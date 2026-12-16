import logging
import time
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import pandas as pd
from confluent_kafka import KafkaError, KafkaException, Producer
from confluent_kafka.admin import AdminClient, NewTopic

from .. import database, repository
from ..config import Settings
from ..data import transform_table
from .schemas import Sale, identity

log = logging.getLogger(__name__)


def ensure_topic(cfg: Settings) -> None:
    client = AdminClient({"bootstrap.servers": cfg.kafka_bootstrap_servers})
    name = cfg.kafka_sales_topic
    job = client.create_topics([NewTopic(name, 3, 1)], request_timeout=10)[name]
    try:
        job.result()
    except KafkaException as error:
        if error.args[0].code() != KafkaError.TOPIC_ALREADY_EXISTS:
            raise


def reserved(cfg: Settings) -> pd.DataFrame:
    # Keep only the configured interval in memory, never Kaggle test.csv.
    parts = pd.read_csv(cfg.data_dir / "train.csv", chunksize=150_000)
    with parts:
        return transform_table(
            pd.concat(
                [
                    chunk[
                        chunk.date.between(str(cfg.simulation_start_date), str(cfg.simulation_end_date))
                    ]
                    for chunk in parts
                ],
                ignore_index=True,
            )
        )


def events(frame: pd.DataFrame, run: str, day: date, expected: int) -> Iterator[Sale]:
    batch = frame[frame.date.eq(pd.Timestamp(day))]
    if len(batch) != expected or batch.duplicated(["store_nbr", "family"]).any():
        raise ValueError(f"Source journalière incomplète ou dupliquée le {day}")
    for row in batch.itertuples():
        yield Sale(
            simulation_id=run,
            event_id=identity(run, day, row.store_nbr, row.family),
            event_type="sale_observed",
            event_date=day,
            store_nbr=row.store_nbr,
            family=row.family,
            sales=row.sales,
            onpromotion=row.onpromotion,
            produced_at=datetime.now(UTC),
            schema_version=1,
        )


def publish(cfg: Settings, batch: Iterator[Sale]) -> int:
    producer = Producer(
        {
            "bootstrap.servers": cfg.kafka_bootstrap_servers,
            "enable.idempotence": True,
            "message.timeout.ms": 15000,
        }
    )
    failures = []
    delivered = 0

    def confirm(error, message):
        nonlocal delivered
        if error:
            failures.append(str(error))
        else:
            delivered += 1

    sent = 0
    for event in batch:
        producer.produce(
            cfg.kafka_sales_topic,
            key=f"{event.simulation_id}:{event.store_nbr}",
            value=event.model_dump_json(),
            on_delivery=confirm,
        )
        sent += 1
        producer.poll(0)
    pending = producer.flush(20)
    if failures or pending or delivered != sent:
        raise RuntimeError(f"Livraison incomplète {delivered}/{sent} {failures[:1]}")
    log.info("topic=%s delivered=%d", cfg.kafka_sales_topic, delivered)
    return delivered


def current(cfg: Settings) -> dict:
    with database.connect() as conn:
        state = repository.status(conn, cfg.simulation_run_id)
    if (state["start_date"], state["end_date"]) != (cfg.simulation_start_date, cfg.simulation_end_date):
        raise repository.Conflict("Période différente de la simulation initialisée.")
    return state


def replay(cfg: Settings, days: int | None = None, repeat: date | None = None) -> None:
    state = current(cfg)
    first = repeat or state["available_date"] + timedelta(days=1)
    last = min(state["end_date"], first + timedelta(days=days - 1)) if days else state["end_date"]
    if repeat:
        if not state["start_date"] <= repeat <= state["available_date"]:
            raise ValueError("Seule une journée déjà clôturée peut être republiée.")
        last = repeat
    if first > last:
        log.info("Simulation terminée")
        return
    ensure_topic(cfg)
    frame = reserved(cfg)
    day = first
    while day <= last:
        started = time.monotonic()
        log.info("simulation=%s date=%s", cfg.simulation_run_id, day)
        publish(cfg, events(frame, cfg.simulation_run_id, day, state["expected"]))
        if repeat:
            return
        while current(cfg)["available_date"] < day:
            if time.monotonic() - started > 120:
                raise TimeoutError("Clôture en attente. Vérifiez le Consumer puis relancez.")
            time.sleep(0.5)
        day += timedelta(days=1)
        if day <= last:
            time.sleep(max(0, cfg.simulation_seconds_per_day - (time.monotonic() - started)))
