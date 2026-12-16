"""At-least-once Kafka, atomic PostgreSQL batches and immutable observations."""

import logging
import re
from collections import defaultdict
from collections.abc import Iterable
from datetime import timedelta

from confluent_kafka import Consumer, KafkaException, Message
from psycopg import Connection
from pydantic import ValidationError

from .. import database
from .. import repository as repo
from ..config import Settings
from ..forecast_service import ForecastService
from .schemas import Sale

log = logging.getLogger(__name__)
Record = tuple[Sale | None, bytes | None]


def decode(messages: Iterable[Message]) -> dict[str, list[Record]]:
    groups = defaultdict(list)
    for msg in messages:
        if msg.error():
            raise KafkaException(msg.error())
        raw = msg.value()
        try:
            sale = Sale.model_validate_json(raw or b"")
            run = sale.simulation_id
        except ValidationError:
            sale = None
            # When JSON is unreadable the producer's partition key still identifies the run.
            key = (msg.key() or b"").split(b":")[0]
            run = key.decode() if re.fullmatch(rb"[A-Za-z0-9_-]{1,64}", key) else ""
        groups[run].append((sale, raw))
    return groups


def ingest(conn: Connection, run: str, records: list[Record], engine: ForecastService) -> dict:
    try:
        state = repo.status(conn, run, lock=True)
    except repo.Missing:
        state = None
    pairs = set(
        conn.execute(
            "SELECT store_nbr,family FROM replay.pairs WHERE simulation_id=%s", (run,)
        ).fetchall()
    )
    ids = [s.event_id for s, _ in records if s]
    known = {
        key: (qty, promo)
        for key, qty, promo in conn.execute(
            "SELECT event_id,sales,onpromotion FROM replay.observations WHERE event_id=ANY(%s)", (ids,)
        )
    }
    inserts, rejects = [], []
    duplicates = 0
    for sale, payload in records:
        if not state:
            reason = "unknown_simulation"
        elif not sale or sale.simulation_id != run:
            reason = "invalid_schema"
        elif (sale.store_nbr, sale.family) not in pairs:
            reason = "unknown_pair"
        elif not state["start_date"] <= sale.event_date <= state["end_date"]:
            reason = "out_of_range"
        elif sale.event_id in known:
            if known[sale.event_id] == (sale.sales, sale.onpromotion):
                duplicates += 1
                continue
            reason = "conflicting_values"
        else:
            known[sale.event_id] = (sale.sales, sale.onpromotion)
            inserts.append(
                (
                    run,
                    sale.event_date,
                    sale.store_nbr,
                    sale.family,
                    sale.event_id,
                    sale.sales,
                    sale.onpromotion,
                    sale.produced_at,
                )
            )
            continue
        rejects.append((run or None, reason, payload))

    with conn.cursor() as cur:
        cur.executemany(
            """INSERT INTO replay.rejections(simulation_id,reason,payload)
                           VALUES (%s,%s,%s)""",
            rejects,
        )
        if inserts:
            cur.executemany(
                """INSERT INTO replay.observations
                (simulation_id,event_date,store_nbr,family,event_id,sales,onpromotion,produced_at)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                inserts,
            )
            # The simulation lock and deterministic IDs already resolve duplicates.
            if cur.rowcount != len(inserts):
                raise repo.Conflict("Écriture concurrente hors protocole.")
    closed = []
    if state:
        conn.execute(
            """UPDATE replay.simulations SET received=received+%s, inserted=inserted+%s,
            duplicates=duplicates+%s,rejected=rejected+%s WHERE simulation_id=%s""",
            (len(records), len(inserts), duplicates, len(rejects), run),
        )
        day = state["available_date"] + timedelta(days=1)
        while day <= state["end_date"]:
            count = conn.execute(
                """SELECT count(*) FROM replay.observations
                WHERE simulation_id=%s AND event_date=%s""",
                (run, day),
            ).fetchone()[0]
            # Unique key + FK to a frozen set of N pairs: N distinct rows prove coverage.
            if count != state["expected"]:
                break
            conn.execute(
                "UPDATE replay.simulations SET available_date=%s WHERE simulation_id=%s", (day, run)
            )
            engine.generate(conn, run, day)
            closed.append(str(day))
            day += timedelta(days=1)
    return {
        "simulation_id": run,
        "received": len(records),
        "inserted": len(inserts),
        "duplicates": duplicates,
        "rejected": len(rejects),
        "closed": closed,
    }


def process(consumer: Consumer, messages: list[Message], engine: ForecastService) -> list[dict]:
    groups = decode(messages)
    with database.connect() as conn:
        results = [ingest(conn, run, groups[run], engine) for run in sorted(groups)]
    # A crash here causes redelivery. No offset is committed before PostgreSQL.
    offsets = consumer.commit(asynchronous=False)
    for partition in offsets or []:
        if partition.error:
            raise KafkaException(partition.error)
    for result in results:
        log.info("committed %s", result)
    return results


def subscribe(cfg: Settings) -> Consumer:
    consumer = Consumer(
        {
            "bootstrap.servers": cfg.kafka_bootstrap_servers,
            "group.id": cfg.kafka_consumer_group,
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
        }
    )
    consumer.subscribe([cfg.kafka_sales_topic])
    return consumer
