from datetime import date
from unittest.mock import Mock

import pandas as pd
import pytest

from salesforecast.config import Settings
from salesforecast.streaming import producer
from salesforecast.streaming.schemas import Sale


def test_deterministic_and_complete():
    frame = pd.DataFrame(
        [
            {
                "date": pd.Timestamp("2017-07-02"),
                "store_nbr": 1,
                "family": "DAIRY",
                "sales": 1.5,
                "onpromotion": 3,
            }
        ]
    )
    day = date(2017, 7, 2)
    sale = next(producer.events(frame, "run", day, 1))
    assert Sale.model_validate_json(sale.model_dump_json()) == sale
    assert sale.event_id == next(producer.events(frame, "run", day, 1)).event_id
    with pytest.raises(ValueError):
        list(producer.events(frame, "run", day, 2))


def test_resume_clock_and_order(monkeypatch):
    dates = [date(2017, 7, i) for i in (2, 3, 4)]
    states = [{"available_date": d, "expected": 1, "end_date": dates[-1]} for d in dates]
    monkeypatch.setattr(
        producer, "current", Mock(side_effect=[states[0], states[0], states[1], states[2]])
    )
    monkeypatch.setattr(producer, "reserved", Mock())
    monkeypatch.setattr(producer, "ensure_topic", Mock())
    monkeypatch.setattr(producer, "events", lambda frame, run, day, n: day)
    send = Mock()
    sleep = Mock()
    monkeypatch.setattr(producer, "publish", send)
    monkeypatch.setattr(producer.time, "sleep", sleep)
    producer.replay(
        Settings(
            simulation_start_date=dates[0], simulation_end_date=dates[-1], simulation_seconds_per_day=10
        ),
        days=2,
    )
    assert [c.args[1] for c in send.call_args_list] == dates[1:]
    assert sleep.call_args_list[0].args[0] == 0.5
    assert 9 < sleep.call_args_list[1].args[0] <= 10
