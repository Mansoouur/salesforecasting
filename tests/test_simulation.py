from datetime import date

import pytest

from salesforecast.config import Settings


@pytest.mark.parametrize("start,end", [(1, 15), (3, 2)])
def test_selection_cutoff_and_order(start, end):
    with pytest.raises(ValueError):
        Settings(simulation_start_date=date(2017, 7, start), simulation_end_date=date(2017, 7, end))
