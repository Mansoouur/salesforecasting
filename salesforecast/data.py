"""Lecture des sources et transformations sans modification des CSV."""

from pathlib import Path

import pandas as pd

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[1] / 'store-sales-time-series-forecasting'
SCHEMAS = {
    'train': ('id', 'date', 'store_nbr', 'family', 'sales', 'onpromotion'),
    'test': ('id', 'date', 'store_nbr', 'family', 'onpromotion'),
    'stores': ('store_nbr', 'city', 'state', 'type', 'cluster'),
    'transactions': ('date', 'store_nbr', 'transactions'),
    'oil': ('date', 'dcoilwtico'),
    'holidays_events': ('date', 'type', 'locale', 'locale_name', 'description', 'transferred'),
    'sample_submission': ('id', 'sales'),
}
NUMERIC = {'id', 'store_nbr', 'sales', 'onpromotion', 'cluster', 'transactions', 'dcoilwtico'}
INTEGER = {'id', 'store_nbr', 'onpromotion', 'cluster', 'transactions'}
CATEGORICAL = {'family', 'city', 'state', 'type', 'locale', 'locale_name', 'description'}


def validate_columns(name, columns):
    absent = set(SCHEMAS[name]) - set(columns)
    if absent:
        raise ValueError(f'{name}.csv : colonnes absentes {sorted(absent)}')


def load_data(data_dir=DEFAULT_DATA_DIR, names=None):
    """Charge les tables demandées ; échoue explicitement si le schéma est incomplet."""
    names = tuple(SCHEMAS if names is None else names)
    unknown = set(names) - SCHEMAS.keys()
    if unknown:
        raise ValueError(f'Tables inconnues : {sorted(unknown)}')
    paths = {name: Path(data_dir) / f'{name}.csv' for name in names}
    missing = [str(path) for path in paths.values() if not path.is_file()]
    if missing:
        raise FileNotFoundError('CSV absents : ' + ', '.join(missing))
    tables = {}
    for name, path in paths.items():
        columns = pd.read_csv(path, nrows=0).columns
        validate_columns(name, columns)
        # Les chaînes répétées sont compactées ; les mesures restent en précision double.
        dtypes = {col: 'category' for col in columns if col in CATEGORICAL or col == 'date'}
        tables[name] = pd.read_csv(path, dtype=dtypes)
    return tables


def parse_dates(series):
    return pd.to_datetime(series.astype('string'), format='%Y-%m-%d', errors='coerce')


def transform_table(frame):
    """Convertit les types et trie les lignes ; aucune imputation ni suppression."""
    result = frame.copy()
    if 'date' in result:
        dates = parse_dates(result['date'])
        if (result['date'].notna() & dates.isna()).any():
            raise ValueError('Dates non interprétables : consulter les contrôles de qualité.')
        result['date'] = dates
    for col in NUMERIC.intersection(result.columns):
        values = pd.to_numeric(result[col], errors='raise')
        if col in INTEGER:
            if ((values.dropna() % 1) != 0).any():
                raise ValueError(f'{col} contient des valeurs non entières.')
            values = pd.to_numeric(values, downcast='integer')
        result[col] = values
    order = [col for col in ('date', 'store_nbr', 'family', 'id') if col in result]
    if order:
        result = result.sort_values(order, kind='stable', na_position='last')
    return result.reset_index(drop=True)


def describe_tables(tables):
    rows = []
    for name, frame in tables.items():
        dates = parse_dates(frame['date']) if 'date' in frame else None
        rows.append({
            'fichier': name + '.csv', 'lignes': len(frame), 'colonnes': frame.shape[1],
            'début': str(dates.min().date()) if dates is not None else '-',
            'fin': str(dates.max().date()) if dates is not None else '-',
            'mémoire_Mio': round(frame.memory_usage(deep=True).sum() / 2**20, 2),
        })
    return pd.DataFrame(rows)
