"""Migrate, seed a virgin reference database and open a simulation."""

import logging
from datetime import timedelta

from psycopg import Connection
from psycopg.types.json import Jsonb

from salesforecast import database
from salesforecast import repository as repo
from salesforecast.config import ROOT, Settings
from salesforecast.forecast_service import ForecastService, digest, service

log = logging.getLogger(__name__)


def ensure_reference(conn: Connection, cfg: Settings, engine: ForecastService) -> None:
    train = cfg.data_dir / "train.csv"
    if digest(train) != engine.metadata["source_sha256"]["train.csv"]:
        raise ValueError("train.csv différent de la source du modèle")
    with conn.cursor() as cur:
        cur.executemany(
            """INSERT INTO salesforecast.stores VALUES (%s,%s,%s,%s,%s)
            ON CONFLICT DO NOTHING""",
            engine.sources["stores"].itertuples(index=False, name=None),
        )
        cur.executemany(
            "INSERT INTO salesforecast.families VALUES (%s) ON CONFLICT DO NOTHING",
            [(f,) for f in engine.metadata["categories"]["family"]],
        )
        if not cur.execute("SELECT 1 FROM salesforecast.sales LIMIT 1").fetchone():
            log.info("Import de la référence Favorita dans la base vide")
            cur.execute("""CREATE TEMP TABLE source_sales (id integer, LIKE salesforecast.sales)
                           ON COMMIT DROP""")
            with (
                train.open("rb") as source,
                cur.copy("COPY source_sales FROM STDIN CSV HEADER") as stream,
            ):
                while chunk := source.read(1024 * 1024):
                    stream.write(chunk)
            cur.execute("""INSERT INTO salesforecast.sales SELECT date,store_nbr,family,sales,onpromotion
                           FROM source_sales""")
        count = cur.execute("SELECT count(*) FROM salesforecast.sales").fetchone()[0]
        if count != 3_000_888:
            raise repo.Conflict("Référence Favorita incomplète ou modifiée. Utilisez une base dédiée.")


def initialize(cfg: Settings, engine: ForecastService) -> dict:
    run, start, end = cfg.simulation_run_id, cfg.simulation_start_date, cfg.simulation_end_date
    if start <= engine.cutoff:
        raise repo.Conflict("Replay antérieur à la fin de la sélection")
    initial = start - timedelta(days=1)
    with database.connect() as conn:
        database.initialize(conn)
        conn.execute((ROOT / "sql/002_sprint2.sql").read_text(encoding="utf8"))
        ensure_reference(conn, cfg, engine)
        conn.execute(
            "INSERT INTO salesforecast.model_versions VALUES (%s,%s) ON CONFLICT DO NOTHING",
            (engine.version, Jsonb(engine.metadata)),
        )
        expected = len(engine.sources["stores"]) * len(engine.metadata["categories"]["family"])
        created = conn.execute(
            """INSERT INTO replay.simulations
            (simulation_id,start_date,end_date,available_date,history_start,model_version,expected)
            VALUES (%s,%s,%s,%s,(SELECT min(date) FROM salesforecast.sales),%s,%s)
            ON CONFLICT DO NOTHING""",
            (run, start, end, initial, engine.version, expected),
        )
        if created.rowcount:
            pairs = conn.execute(
                """INSERT INTO replay.pairs SELECT %s,store_nbr,family
                FROM salesforecast.sales WHERE date=%s""",
                (run, initial),
            )
            if pairs.rowcount != expected:
                raise repo.Conflict("Couverture initiale incomplète")
        state = repo.status(conn, run)
        if state["start_date"] != start or state["end_date"] != end:
            raise repo.Conflict("Choisissez un nouvel identifiant pour changer de période.")
        return engine.generate(conn, run, initial)


log = logging.getLogger(__name__)

if __name__ == "__main__":
    config = Settings()
    config.configure_logging()
    log.info("Initialisation %s", initialize(config, service()))
