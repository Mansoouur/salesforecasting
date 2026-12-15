"""PostgreSQL access for the public read model and simulation state."""

from datetime import date, timedelta
from typing import Any

import pandas as pd
from psycopg import Connection
from psycopg.rows import dict_row


class Missing(LookupError):
    """Unknown resource."""


class Conflict(ValueError):
    """Request incompatible with the closed interval or the pinned model."""


def rows(conn: Connection, query: str, *params: object) -> list[dict[str, Any]]:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(query, params).fetchall()


def status(conn: Connection, run: str, *, lock: bool = False) -> dict:
    result = rows(
        conn,
        """SELECT *, available_date AS last_complete_date,
        CASE WHEN available_date=end_date THEN 'finished'
             WHEN received=0 THEN 'initialized' ELSE 'in_progress' END AS state
        FROM replay.simulations WHERE simulation_id=%s"""
        + (" FOR UPDATE" if lock else ""),
        run,
    )
    if not result:
        raise Missing("Simulation inconnue. Initialisez-la avant de continuer.")
    return result[0]


def check_origin(state: dict, origin: date) -> None:
    if not state["start_date"] - timedelta(days=1) <= origin <= state["available_date"]:
        raise Conflict("Origine en dehors des journées clôturées de la simulation.")


def check_pair(conn: Connection, run: str, store: int, family: str) -> None:
    if not conn.execute(
        """SELECT 1 FROM replay.pairs
        WHERE simulation_id=%s AND store_nbr=%s AND family=%s""",
        (run, store, family),
    ).fetchone():
        raise Missing("Magasin ou famille introuvable.")


def history(conn: Connection, run: str, store: int, family: str, start: date, end: date) -> list[dict]:
    if end > status(conn, run)["available_date"]:
        raise Conflict("La journée demandée n'est pas encore clôturée.")
    check_pair(conn, run, store, family)
    return rows(
        conn,
        """SELECT date,sales,onpromotion FROM replay.available_sales
        WHERE simulation_id=%s AND store_nbr=%s AND family=%s AND date BETWEEN %s AND %s
        ORDER BY date""",
        run,
        store,
        family,
        start,
        end,
    )


def window(conn: Connection, run: str, origin: date) -> pd.DataFrame:
    query = conn.execute(
        """SELECT date,store_nbr,family,sales,onpromotion FROM replay.available_sales
        WHERE simulation_id=%s AND date BETWEEN %s AND %s""",
        (run, origin - timedelta(days=28), origin),
    )
    return pd.DataFrame(query.fetchall(), columns=[c.name for c in query.description])


def forecasts(conn: Connection, run: str, store: int, family: str, origin: date) -> list[dict]:
    check_origin(status(conn, run), origin)
    check_pair(conn, run, store, family)
    return rows(
        conn,
        """SELECT * FROM replay.forecasts WHERE simulation_id=%s
        AND store_nbr=%s AND family=%s AND forecast_origin=%s ORDER BY horizon""",
        run,
        store,
        family,
        origin,
    )


def save(conn: Connection, run: str, origin: date, version: str, frame: pd.DataFrame) -> None:
    with conn.cursor().copy("""COPY replay.forecasts
        (simulation_id,forecast_origin,store_nbr,family,horizon,target_date,predicted_sales,model_version)
        FROM STDIN""") as stream:
        for row in frame.itertuples(index=False):
            stream.write_row(
                (
                    run,
                    origin,
                    row.store_nbr,
                    row.family,
                    row.horizon,
                    row.target_date.date(),
                    row.predicted_sales,
                    version,
                )
            )
