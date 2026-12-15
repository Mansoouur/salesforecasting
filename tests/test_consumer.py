from datetime import UTC, date, datetime
from unittest.mock import MagicMock, Mock

import psycopg
import pytest
from pydantic import ValidationError

from salesforecast import database
from salesforecast import repository as repo
from salesforecast.forecast_service import service
from salesforecast.streaming.consumer import decode, ingest, process
from salesforecast.streaming.schemas import Sale, identity


def example(run, day=2, store=1, family="GROCERY I", sales=1222.0):
    event_date = date(2017, 7, day)
    return Sale(
        simulation_id=run,
        event_id=identity(run, event_date, store, family),
        event_type="sale_observed",
        event_date=event_date,
        store_nbr=store,
        family=family,
        sales=sales,
        onpromotion=0,
        produced_at=datetime.now(UTC),
        schema_version=1,
    )


@pytest.mark.parametrize(
    "update",
    [
        {"sales": -1},
        {"sales": float("nan")},
        {"sales": float("inf")},
        {"onpromotion": -1},
        {"event_id": "wrong"},
        {"schema_version": 2},
    ],
)
def test_invalid_schema(update):
    with pytest.raises(ValidationError):
        Sale.model_validate({**example("run").model_dump(), **update})


def test_invalid_json():
    msg = Mock()
    msg.error.return_value = None
    msg.key.return_value = b"run:1"
    msg.value.return_value = b"malformed"
    assert decode([msg]) == {"run": [(None, b"malformed")]}


def test_no_offset_on_postgres_failure_and_recovery(monkeypatch):
    consumer = Mock()
    failure = MagicMock()
    failure.__exit__.side_effect = psycopg.OperationalError("transaction failed")
    monkeypatch.setattr(database, "connect", Mock(side_effect=[failure, MagicMock()]))
    monkeypatch.setattr("salesforecast.streaming.consumer.ingest", Mock(return_value={}))
    msg = Mock()
    msg.error.return_value = None
    msg.value.return_value = example("run").model_dump_json().encode()
    consumer.commit.return_value = []
    with pytest.raises(psycopg.OperationalError):
        process(consumer, [msg], Mock())
    consumer.commit.assert_not_called()
    process(consumer, [msg], Mock())
    consumer.commit.assert_called_once_with(asynchronous=False)


def test_conflicts_out_of_order_and_quarantine(run):
    with database.connect() as conn, conn.transaction(force_rollback=True):
        sale = example(run)
        batch = [
            example(run, 3),
            sale,
            sale,
            example(run, sales=0),
            example(run, day=1),
            example(run, store=999),
            example(run, family="UNKNOWN"),
        ]
        records = [(s, s.model_dump_json().encode()) for s in batch] + [(None, b"bad")]
        result = ingest(conn, run, records, service())
        assert result["inserted"] == 2 and result["duplicates"] == 1 and result["rejected"] == 5
        assert repo.status(conn, run)["available_date"] == date(2017, 7, 1)
        assert (
            conn.execute(
                "SELECT count(*) FROM replay.available_sales WHERE simulation_id=%s AND date>='2017-07-02'",
                (run,),
            ).fetchone()[0]
            == 0
        )
        assert (
            conn.execute(
                "SELECT sales FROM replay.observations WHERE event_id=%s", (sale.event_id,)
            ).fetchone()[0]
            == sale.sales
        )
        reasons = [
            r[0]
            for r in conn.execute("SELECT reason FROM replay.rejections WHERE simulation_id=%s", (run,))
        ]
        assert sorted(reasons) == [
            "conflicting_values",
            "invalid_schema",
            "out_of_range",
            "unknown_pair",
            "unknown_pair",
        ]
        assert ingest(conn, run, [(sale, b"")], service())["duplicates"] == 1
