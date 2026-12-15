"""Inference only. The builder, categorical encoding and predictor belong to Sprint 1."""

import hashlib
import json
from datetime import date
from functools import lru_cache
from pathlib import Path
from threading import Lock

import pandas as pd
from lightgbm.basic import LightGBMError
from psycopg import Connection

from . import model
from . import repository as repo
from .config import Settings
from .data import load_data, transform_table
from .features import CATEGORIES, EXCLUDED, FeatureBuilder


class ModelUnavailable(RuntimeError):
    """Cannot use the configured native artifact."""


def digest(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


class ForecastService:
    def __init__(self, cfg: Settings):
        try:
            self.booster, self.metadata = model.load(cfg.model_path)
            self.version = self.metadata["model_version"]
            manifest = json.loads((cfg.model_path.parent / "manifest.json").read_text(encoding="utf8"))
            if (
                manifest["selected_run"] != self.version
                or digest(cfg.model_path / "model.txt") != manifest["model_sha256"]
                or self.metadata["features"] != self.booster.feature_name()
                or [self.metadata["categories"][c] for c in CATEGORIES]
                != self.booster.pandas_categorical
            ):
                raise ValueError("Artefact incompatible")
            self.cutoff = max(
                date.fromisoformat(self.metadata["windows"][part]["label_max"])
                for part in ("train", "validation")
            )
            self.sources = {}
            for name, frame in load_data(cfg.data_dir, ["stores", "oil", "holidays_events"]).items():
                file = name + ".csv"
                if digest(cfg.data_dir / file) != self.metadata["source_sha256"][file]:
                    raise ValueError("Source incompatible")
                self.sources[name] = transform_table(frame)
        except (OSError, ValueError, TypeError, KeyError, LightGBMError) as error:
            raise ModelUnavailable("Modèle ou sources d'inférence indisponibles.") from error
        self.lock = Lock()

    def features(self, history: pd.DataFrame, origin: date, expected: int) -> pd.DataFrame:
        if origin < self.cutoff:
            raise repo.Conflict("La sélection du modèle utilise encore cette période.")
        train = transform_table(history)
        end = pd.Timestamp(origin)
        train = train[train.date.between(end - pd.Timedelta(days=28), end)]
        if len(train) != 29 * expected or train.groupby("date").size().ne(expected).any():
            raise repo.Conflict("Historique insuffisant pour le retard de 28 jours.")
        tables = {
            key: value[value.date <= end] if "date" in value else value
            for key, value in self.sources.items()
        }
        frame = FeatureBuilder(dict(tables, train=train)).dataset([origin], labels=False)
        if (
            len(frame) != expected * 15
            or [c for c in frame if c not in EXCLUDED] != self.metadata["features"]
        ):
            raise ModelUnavailable("Schéma des variables incompatible.")
        return frame

    def predict(self, history: pd.DataFrame, origin: date, expected: int) -> pd.DataFrame:
        frame = self.features(history, origin, expected)
        with self.lock:
            frame["predicted_sales"] = model.predict(self.booster, self.metadata, frame)
        return frame

    def generate(self, conn: Connection, run: str, origin: date) -> dict:
        # All writers serialize on this row, including simultaneous HTTP POSTs.
        state = repo.status(conn, run, lock=True)
        repo.check_origin(state, origin)
        if state["model_version"] != self.version:
            raise repo.Conflict("La simulation utilise une autre version du modèle.")
        count = conn.execute(
            """SELECT count(*) FROM replay.forecasts
            WHERE simulation_id=%s AND forecast_origin=%s AND model_version=%s""",
            (run, origin, self.version),
        ).fetchone()[0]
        if count and count != state["expected"] * 15:
            raise repo.Conflict("Prévisions incomplètes en base.")
        if not count:
            frame = self.predict(repo.window(conn, run, origin), origin, state["expected"])
            repo.save(conn, run, origin, self.version, frame)
        return {
            "simulation_id": run,
            "forecast_origin": origin,
            "model_version": self.version,
            "rows": state["expected"] * 15,
            "created": not count,
        }


@lru_cache(maxsize=1)
def service() -> ForecastService:
    return ForecastService(Settings())
