"""Stockage PostgreSQL transactionnel et rejouable. Connexion via DATABASE_URL."""
import os
import uuid
from pathlib import Path
import pandas as pd
import psycopg
from psycopg.types.json import Jsonb


def connect():
    return psycopg.connect(os.environ['DATABASE_URL'], connect_timeout=5)


def initialize(conn):
    # Sérialise les migrations concurrentes ; libéré à la fin de la transaction.
    conn.execute('SELECT pg_advisory_xact_lock(739152001)')
    conn.execute((Path(__file__).resolve().parents[1]/'sql'/'001_initial.sql').read_text(encoding='utf-8'))


def sync_data(conn, stores, sales):
    """COPY vers staging temporaire puis UPSERT ; aucune modification des sources."""
    with conn.cursor() as cur:
        cur.executemany('INSERT INTO salesforecast.stores VALUES (%s,%s,%s,%s,%s) ON CONFLICT(store_nbr) DO UPDATE SET city=excluded.city,state=excluded.state,store_type=excluded.store_type,cluster=excluded.cluster',
                        stores[['store_nbr','city','state','type','cluster']].itertuples(index=False, name=None))
        cur.executemany('INSERT INTO salesforecast.families VALUES (%s) ON CONFLICT DO NOTHING', [(str(x),) for x in sales.family.unique()])
        cur.execute('CREATE TEMP TABLE sales_stage (LIKE salesforecast.sales INCLUDING DEFAULTS) ON COMMIT DROP')
        with cur.copy('COPY sales_stage(date,store_nbr,family,sales,onpromotion) FROM STDIN') as copy:
            for row in sales[['date','store_nbr','family','sales','onpromotion']].itertuples(index=False, name=None):
                copy.write_row(tuple(None if pd.isna(x) else x for x in row))
        cur.execute('INSERT INTO salesforecast.sales SELECT * FROM sales_stage ON CONFLICT(date,store_nbr,family) DO UPDATE SET sales=excluded.sales,onpromotion=excluded.onpromotion')
        cur.execute('DROP TABLE sales_stage')


def save_forecasts(conn, frame, metadata):
    if frame.empty or frame.origin.nunique() != 1:
        raise ValueError('Une seule origine non vide par exécution')
    origin = pd.Timestamp(frame.origin.iloc[0]).date()
    model_version = metadata['model_version']
    run_id = uuid.uuid5(uuid.NAMESPACE_URL, f'SalesForecastAI:{model_version}:{origin}')
    with conn.cursor() as cur:
        cur.execute('INSERT INTO salesforecast.model_versions VALUES (%s,%s) ON CONFLICT DO NOTHING', (model_version, Jsonb(metadata)))
        cur.execute('INSERT INTO salesforecast.forecast_runs(run_id,origin,model_version) VALUES (%s,%s,%s) ON CONFLICT(origin,model_version) DO UPDATE SET origin=excluded.origin RETURNING run_id', (run_id, origin, model_version))
        run_id = cur.fetchone()[0]
        rows = [(run_id, origin, int(r.store_nbr), str(r.family), pd.Timestamp(r.target_date).date(), int(r.horizon), float(r.prediction)) for r in frame.itertuples()]
        cur.executemany('INSERT INTO salesforecast.forecasts VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(run_id,store_nbr,family,horizon) DO UPDATE SET prediction=excluded.prediction', rows)
    return str(run_id)


def query_forecasts(conn, run_id):
    with conn.cursor() as cur:
        cur.execute('SELECT f.*,r.model_version FROM salesforecast.forecasts f JOIN salesforecast.forecast_runs r USING(run_id,origin) WHERE f.run_id=%s ORDER BY f.store_nbr,f.family,f.horizon', (run_id,))
        return pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])
