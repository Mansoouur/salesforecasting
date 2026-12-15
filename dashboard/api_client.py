import os

import httpx
from dotenv import load_dotenv

load_dotenv()
BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")
RUN = os.getenv("SIMULATION_RUN_ID", "demo-01")


client = httpx.Client(base_url=BASE_URL, timeout=15)


class ApiError(Exception):
    pass


def get(path: str, **params: object):
    try:
        response = client.get(f"/api/v1/{path}", params={"simulation_id": RUN, **params}, timeout=15)
        if response.status_code == 422:
            raise ApiError("Vérifiez les dates, le magasin et la famille sélectionnés.")
        if response.is_error:
            raise ApiError(response.json().get("detail", "Erreur du service de ventes."))
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ApiError("API indisponible. Vérifiez le service puis actualisez la page.") from exc


def ready() -> bool:
    try:
        return client.get("/ready", params={"simulation_id": RUN}, timeout=10).is_success
    except httpx.HTTPError:
        return False
