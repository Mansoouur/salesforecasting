import os
from pathlib import Path
import pandas as pd
import pytest


def test_sql_constraints_present():
    sql = (Path(__file__).resolve().parents[1]/'sql/001_initial.sql').read_text()
    for constraint in ('PRIMARY KEY', 'FOREIGN KEY', 'REFERENCES', 'UNIQUE', 'horizon BETWEEN 1 AND 15', 'target_date = origin + horizon'):
        assert constraint in sql


@pytest.mark.integration
@pytest.mark.skipif(not os.environ.get('DATABASE_URL'), reason='DATABASE_URL absent')
def test_postgres_roundtrip_replay_constraints():
    import psycopg
    from salesforecast.database import connect, initialize, sync_data, save_forecasts, query_forecasts
    stores = pd.DataFrame({'store_nbr':[999999], 'city':['test'], 'state':['test'], 'type':['A'], 'cluster':[1]})
    sales = pd.DataFrame({'date':[pd.Timestamp('2017-08-15')], 'store_nbr':[999999], 'family':['__unit_test__'], 'sales':[0.], 'onpromotion':[0]})
    forecasts = pd.DataFrame({'origin':[pd.Timestamp('2017-08-15')], 'target_date':[pd.Timestamp('2017-08-16')],
                              'store_nbr':[999999], 'family':['__unit_test__'], 'horizon':[1], 'prediction':[3.]})
    conn = connect()
    try:
        initialize(conn)
        initialize(conn)
        sync_data(conn,stores,sales)
        sync_data(conn,stores,sales)
        run = save_forecasts(conn,forecasts,{'model_version':'__unit_test__'})
        assert run == save_forecasts(conn,forecasts,{'model_version':'__unit_test__'})
        result = query_forecasts(conn,run)
        assert len(result) == 1 and result.prediction.iloc[0] == 3
        assert conn.execute("SELECT count(*) FROM salesforecast.sales WHERE family='__unit_test__'").fetchone()[0] == 1
        for field,value in [('horizon',16),('prediction',-1.),('prediction',float('nan')),('target_date',pd.Timestamp('2017-08-18')),('store_nbr',-999)]:
            bad = forecasts.copy()
            bad[field] = value
            with pytest.raises(psycopg.IntegrityError):
                with conn.transaction():
                    save_forecasts(conn,bad,{'model_version':'__unit_test__'})
    finally:
        conn.rollback()
        conn.close()
