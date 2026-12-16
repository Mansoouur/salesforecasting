import os
from datetime import date
from uuid import uuid4

import pytest
from dotenv import load_dotenv

load_dotenv()


@pytest.fixture(scope="session")
def run():
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL absent")
    from salesforecast.config import Settings
    from salesforecast.forecast_service import service
    from scripts.initialize_simulation import initialize

    cfg = Settings(
        simulation_run_id="pytest-" + uuid4().hex[:12],
        simulation_start_date=date(2017, 7, 2),
        simulation_end_date=date(2017, 7, 3),
    )
    initialize(cfg, service())
    return cfg.simulation_run_id


def pytest_collection_modifyitems(items):
    for item in items:
        if "run" in getattr(item, "fixturenames", []):
            item.add_marker(pytest.mark.integration)
