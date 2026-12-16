from datetime import date

import httpx
import pandas as pd
import pytest

from dashboard import api_client, components


def test_unreachable_api(monkeypatch):
    def offline(*args, **kwargs):
        raise httpx.ConnectError("private")

    monkeypatch.setattr(api_client.client, "get", offline)
    with pytest.raises(api_client.ApiError, match="API indisponible"):
        api_client.get("stores")
    assert not api_client.ready()


@pytest.mark.parametrize("sales", [[0] * 15, [7] * 14, []])
def test_no_percentage_without_valid_baseline(monkeypatch, sales):
    values = []

    class Column:
        def html(self, text):
            values.append(text)

    monkeypatch.setattr(components.st, "columns", lambda n, **kwargs: [Column() for _ in range(n)])
    day = date(2017, 7, 1)
    components.metrics(
        pd.DataFrame(),
        [{"sales": s} for s in sales],
        pd.DataFrame({"predicted_sales": [1.0] * 15}),
        day,
        day,
        day,
    )
    assert len(values) == 5 and "Comparaison impossible" in values[-1]
    assert "%" not in values[-1]
