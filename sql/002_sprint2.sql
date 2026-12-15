CREATE SCHEMA IF NOT EXISTS replay;
CREATE INDEX IF NOT EXISTS sales_series ON salesforecast.sales(store_nbr, family, date);

CREATE TABLE IF NOT EXISTS replay.simulations (
    simulation_id text PRIMARY KEY,
    start_date date NOT NULL,
    end_date date NOT NULL,
    available_date date NOT NULL,
    history_start date NOT NULL,
    model_version text NOT NULL REFERENCES salesforecast.model_versions,
    expected integer NOT NULL CHECK (expected > 0),
    received bigint NOT NULL DEFAULT 0,
    inserted bigint NOT NULL DEFAULT 0,
    duplicates bigint NOT NULL DEFAULT 0,
    rejected bigint NOT NULL DEFAULT 0,
    CHECK (received = inserted + duplicates + rejected),
    CHECK (start_date <= end_date AND available_date BETWEEN start_date - 1 AND end_date),
    UNIQUE (simulation_id, model_version)
);

-- Freeze the exact set of permitted keys for each run.
CREATE TABLE IF NOT EXISTS replay.pairs (
    simulation_id text REFERENCES replay.simulations,
    store_nbr integer REFERENCES salesforecast.stores,
    family text REFERENCES salesforecast.families,
    PRIMARY KEY (simulation_id, store_nbr, family)
);

CREATE TABLE IF NOT EXISTS replay.observations (
    simulation_id text NOT NULL,
    event_date date NOT NULL,
    store_nbr integer NOT NULL,
    family text NOT NULL,
    event_id text UNIQUE NOT NULL,
    sales double precision NOT NULL CHECK (sales >= 0 AND sales < 'Infinity'::float8),
    onpromotion integer NOT NULL CHECK (onpromotion >= 0),
    produced_at timestamptz NOT NULL,
    received_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (simulation_id, event_date, store_nbr, family),
    FOREIGN KEY (simulation_id,store_nbr,family) REFERENCES replay.pairs
);
CREATE INDEX IF NOT EXISTS replay_series ON replay.observations(simulation_id,store_nbr,family,event_date);

CREATE TABLE IF NOT EXISTS replay.rejections (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    simulation_id text,
    reason text NOT NULL,
    payload bytea,
    rejected_at timestamptz NOT NULL DEFAULT now()
);

CREATE OR REPLACE VIEW replay.progress AS
SELECT s.simulation_id, o.event_date, count(*) AS observed, s.expected,
       count(*) = s.expected AS complete, o.event_date <= s.available_date AS published
FROM replay.simulations s JOIN replay.observations o USING (simulation_id)
GROUP BY s.simulation_id, o.event_date;

-- Only closed dates reach readers. Reference rows after the initial cutoff never enter.
CREATE OR REPLACE VIEW replay.available_sales AS
SELECT p.simulation_id, a.date, a.store_nbr, a.family, a.sales, a.onpromotion
FROM replay.pairs p JOIN replay.simulations s USING (simulation_id)
JOIN salesforecast.sales a USING (store_nbr,family)
WHERE a.date < s.start_date
UNION ALL
SELECT simulation_id, event_date, store_nbr, family, sales, onpromotion
FROM replay.observations JOIN replay.simulations USING (simulation_id)
WHERE event_date BETWEEN start_date AND available_date;

CREATE TABLE IF NOT EXISTS replay.forecasts (
    simulation_id text NOT NULL,
    forecast_origin date NOT NULL,
    store_nbr integer NOT NULL,
    family text NOT NULL,
    horizon smallint NOT NULL CHECK (horizon BETWEEN 1 AND 15),
    target_date date NOT NULL CHECK (target_date = forecast_origin + horizon),
    predicted_sales double precision NOT NULL CHECK (predicted_sales >= 0 AND predicted_sales < 'Infinity'::float8),
    model_version text NOT NULL,
    generated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (simulation_id,forecast_origin,model_version,store_nbr,family,horizon),
    FOREIGN KEY (simulation_id,store_nbr,family) REFERENCES replay.pairs,
    FOREIGN KEY (simulation_id,model_version) REFERENCES replay.simulations(simulation_id,model_version)
);
CREATE INDEX IF NOT EXISTS replay_targets ON replay.forecasts(simulation_id,store_nbr,family,target_date);
