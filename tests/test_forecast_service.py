from datetime import date

import numpy as np
import pandas as pd
import pytest

from salesforecast import database, model
from salesforecast import repository as repo
from salesforecast.config import Settings
from salesforecast.forecast_service import ForecastService, ModelUnavailable, service


def test_missing_artifact(tmp_path):
    with pytest.raises(ModelUnavailable):
        ForecastService(Settings(model_path=tmp_path))


def test_inference_parity_and_future_mutation(run, monkeypatch):
    monkeypatch.setattr(model, "fit", lambda *a, **kw: pytest.fail("unexpected training"))
    engine = service()
    assert engine is service()
    origin = date(2017, 7, 1)
    with database.connect() as conn:
        history = repo.window(conn, run, origin)
    result = engine.predict(history, origin, 1782)
    assert len(result) == 26730 and result.sales.isna().all()
    assert set(result.horizon) == set(range(1, 16))
    assert ((result.target_date - result.origin).dt.days == result.horizon).all()
    assert engine.booster.feature_name() == engine.metadata["features"]
    with pytest.raises(repo.Conflict):
        engine.features(history.iloc[1:], origin, 1782)
    future = history.head().assign(date=date(2017, 7, 2), sales=1e9, onpromotion=100)
    mutated = engine.predict(pd.concat([history, future]), origin, 1782)
    np.testing.assert_array_equal(result.predicted_sales, mutated.predicted_sales)
    np.testing.assert_array_equal(
        result.predicted_sales,
        model.predict(engine.booster, engine.metadata, result.drop(columns="predicted_sales")),
    )


def test_metadata_order_must_match_booster(tmp_path):
    import json
    import shutil

    cfg = Settings()
    if not (cfg.model_path / "model.txt").is_file():
        pytest.skip("Artefact natif absent")
    folder = tmp_path / "model"
    folder.mkdir()
    shutil.copyfile(cfg.model_path / "model.txt", folder / "model.txt")
    shutil.copyfile(cfg.model_path.parent / "manifest.json", tmp_path / "manifest.json")
    metadata = json.loads((cfg.model_path / "metadata.json").read_text(encoding="utf8"))
    metadata["features"].reverse()
    (folder / "metadata.json").write_text(json.dumps(metadata), encoding="utf8")
    with pytest.raises(ModelUnavailable):
        ForecastService(Settings(model_path=folder))
