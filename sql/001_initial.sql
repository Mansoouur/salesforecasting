CREATE SCHEMA IF NOT EXISTS salesforecast;
CREATE TABLE IF NOT EXISTS salesforecast.stores (
 store_nbr integer PRIMARY KEY, city text NOT NULL, state text NOT NULL,
 store_type text NOT NULL, cluster integer NOT NULL
);
CREATE TABLE IF NOT EXISTS salesforecast.families (family text PRIMARY KEY);
CREATE TABLE IF NOT EXISTS salesforecast.sales (
 date date NOT NULL, store_nbr integer REFERENCES salesforecast.stores,
 family text REFERENCES salesforecast.families, sales double precision NOT NULL
 CHECK (sales >= 0 AND sales < 'Infinity'::float8),
 onpromotion integer CHECK (onpromotion >= 0), PRIMARY KEY(date, store_nbr, family)
);
CREATE TABLE IF NOT EXISTS salesforecast.model_versions (
 model_version text PRIMARY KEY, metadata jsonb NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS salesforecast.forecast_runs (
 run_id uuid PRIMARY KEY, origin date NOT NULL,
 model_version text NOT NULL REFERENCES salesforecast.model_versions,
 created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(run_id, origin), UNIQUE(origin, model_version)
);
CREATE TABLE IF NOT EXISTS salesforecast.forecasts (
 run_id uuid NOT NULL, origin date NOT NULL,
 store_nbr integer NOT NULL REFERENCES salesforecast.stores,
 family text NOT NULL REFERENCES salesforecast.families,
 target_date date NOT NULL, horizon smallint NOT NULL CHECK (horizon BETWEEN 1 AND 15),
 prediction double precision NOT NULL CHECK (prediction >= 0 AND prediction < 'Infinity'::float8),
 PRIMARY KEY(run_id, store_nbr, family, horizon),
 FOREIGN KEY(run_id, origin) REFERENCES salesforecast.forecast_runs(run_id, origin),
 CHECK (target_date = origin + horizon), UNIQUE(run_id, store_nbr, family, target_date)
);
CREATE INDEX IF NOT EXISTS forecasts_lookup ON salesforecast.forecasts(store_nbr, family, target_date);
