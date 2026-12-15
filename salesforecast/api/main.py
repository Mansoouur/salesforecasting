from collections.abc import Iterator
from datetime import date
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse

from .. import database
from .. import repository as repo
from ..config import Settings
from ..forecast_service import ModelUnavailable, service
from .schemas import (
    Forecast,
    Generation,
    GenerationRequest,
    Health,
    Observation,
    Status,
    Store,
)

app = FastAPI(
    title="SalesForecastAI",
    version="2.0",
    description="Ventes Favorita à la clôture simulée et prévisions LightGBM à 15 jours.",
)
router = APIRouter(
    prefix="/api/v1",
    responses={
        404: {"description": "Simulation, magasin ou famille introuvable"},
        409: {"description": "Journée non clôturée ou état incompatible"},
        422: {"description": "Paramètres invalides"},
        503: {"description": "PostgreSQL ou modèle indisponible"},
    },
)
cfg = Settings()
Run = Annotated[str, Query(pattern=r"^[A-Za-z0-9_-]{1,64}$", description="Identifiant de simulation")]
StoreNumber = Annotated[int, Query(gt=0, le=2147483647, examples=[1])]
Family = Annotated[str, Query(min_length=1, max_length=100, examples=["GROCERY I"])]
Origin = Annotated[date, Query(description="Date de clôture, incluse", examples=["2017-07-01"])]


def connection() -> Iterator[psycopg.Connection]:
    try:
        with database.connect() as conn:
            yield conn
    except KeyError as error:
        raise HTTPException(503, "Configuration PostgreSQL manquante.") from error


DB = Annotated[psycopg.Connection, Depends(connection, scope="function")]


@app.exception_handler(psycopg.Error)
def unavailable(request: Request, exc: psycopg.Error) -> JSONResponse:
    return JSONResponse({"detail": "PostgreSQL indisponible ou simulation non initialisée."}, 503)


@app.exception_handler(ModelUnavailable)
def no_model(request: Request, exc: ModelUnavailable) -> JSONResponse:
    return JSONResponse({"detail": "Modèle LightGBM indisponible."}, 503)


@app.exception_handler(repo.Missing)
@app.exception_handler(repo.Conflict)
def invalid_state(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, 404 if isinstance(exc, repo.Missing) else 409)


@app.get("/health", tags=["Service"], summary="Vérifier le processus HTTP")
def health() -> Health:
    return Health(status="ok")


@app.get(
    "/ready",
    tags=["Service"],
    summary="Vérifier PostgreSQL, le modèle et la simulation",
    responses={503: {"description": "Inférence indisponible"}},
)
def ready(conn: DB, simulation_id: Run = cfg.simulation_run_id) -> Health:
    engine = service()
    try:
        state = repo.status(conn, simulation_id)
    except repo.Missing as error:
        raise HTTPException(503, str(error)) from error
    origin = state["available_date"]
    if (
        state["model_version"] != engine.version
        or origin < engine.cutoff
        or len(repo.window(conn, simulation_id, origin)) != 29 * state["expected"]
    ):
        raise HTTPException(503, "Modèle incompatible ou fenêtre de données incomplète.")
    return Health(status="ready", model_version=engine.version)


@router.get("/stores", summary="Lister les magasins disponibles", tags=["Catalogue"])
def stores(conn: DB, simulation_id: Run = cfg.simulation_run_id) -> list[Store]:
    repo.status(conn, simulation_id)
    return repo.rows(
        conn,
        """SELECT store_nbr,city,state,store_type AS type,cluster
        FROM salesforecast.stores WHERE store_nbr IN
        (SELECT store_nbr FROM replay.pairs WHERE simulation_id=%s) ORDER BY store_nbr""",
        simulation_id,
    )


@router.get("/families", summary="Lister les familles de produits", tags=["Catalogue"])
def families(conn: DB, simulation_id: Run = cfg.simulation_run_id) -> list[str]:
    repo.status(conn, simulation_id)
    return [
        r[0]
        for r in conn.execute(
            """SELECT DISTINCT family FROM replay.pairs
        WHERE simulation_id=%s ORDER BY family""",
            (simulation_id,),
        )
    ]


@router.get(
    "/sales/history", summary="Lire les ventes observées sur une période inclusive", tags=["Ventes"]
)
def history(
    conn: DB,
    store_nbr: StoreNumber,
    family: Family,
    start_date: date,
    end_date: date,
    simulation_id: Run = cfg.simulation_run_id,
) -> list[Observation]:
    if start_date > end_date:
        raise HTTPException(422, "La fin précède le début de la période.")
    return repo.history(conn, simulation_id, store_nbr, family, start_date, end_date)


@router.get("/forecasts", summary="Lire J+1 à J+15 pour une série", tags=["Prévisions"])
def forecasts(
    conn: DB,
    store_nbr: StoreNumber,
    family: Family,
    forecast_origin: Origin,
    simulation_id: Run = cfg.simulation_run_id,
) -> list[Forecast]:
    """Une liste vide indique que les prévisions ne sont pas encore générées."""
    return repo.forecasts(conn, simulation_id, store_nbr, family, forecast_origin)


@router.post(
    "/forecasts/generate",
    summary="Calculer et conserver une origine complète",
    tags=["Prévisions"],
    responses={201: {"model": Generation, "description": "Prévisions créées"}},
)
def generate(conn: DB, body: GenerationRequest, response: Response) -> Generation:
    """Retourne 200 si la même version existe déjà et 201 à la première écriture."""
    result = Generation(**service().generate(conn, body.simulation_id, body.forecast_origin))
    response.status_code = 201 if result.created else 200
    return result


@router.get(
    "/simulation/status", summary="Suivre les clôtures et les compteurs Kafka", tags=["Simulation"]
)
def status(conn: DB, simulation_id: Run = cfg.simulation_run_id) -> Status:
    return Status(**repo.status(conn, simulation_id))


app.include_router(router)
