"""Diagnostic non destructif au grain de chaque source."""

import numpy as np
import pandas as pd

from .data import INTEGER, NUMERIC, parse_dates

KEYS = {
    'train': ['date', 'store_nbr', 'family'],
    'test': ['date', 'store_nbr', 'family'],
    'stores': ['store_nbr'], 'oil': ['date'],
    'transactions': ['date', 'store_nbr'], 'sample_submission': ['id'],
}


def quality_checks(tables):
    """Retourne des comptes et dénominateurs, y compris les anomalies conservées."""
    rows = []

    def add(table, check, count, total):
        rows.append({'table': table, 'contrôle': check, 'nombre': int(count),
                     'base': int(total), '%': round(100 * count / total, 4) if total else 0.0})

    for name, frame in tables.items():
        n = len(frame)
        add(name, 'valeurs manquantes (cellules)', frame.isna().sum().sum(), frame.size)
        for col in frame:
            if frame[col].isna().any():
                add(name, f'manquants : {col}', frame[col].isna().sum(), n)
        add(name, 'doublons exacts excédentaires', frame.duplicated().sum(), n)
        if name in KEYS:
            add(name, 'doublons de clé excédentaires', frame.duplicated(KEYS[name]).sum(), n)
            add(name, 'lignes sans clé complète', frame[KEYS[name]].isna().any(axis=1).sum(), n)
        if 'id' in frame:
            add(name, 'id dupliqués excédentaires', frame['id'].duplicated().sum(), n)
        if 'date' in frame:
            dates = parse_dates(frame['date'])
            add(name, 'dates invalides hors valeurs manquantes',
                (dates.isna() & frame['date'].notna()).sum(), n)
            add(name, 'retours en arrière dans l’ordre source', (dates.diff() < pd.Timedelta(0)).sum(), n)
        for col in NUMERIC.intersection(frame.columns):
            numeric = pd.to_numeric(frame[col], errors='coerce')
            add(name, f'{col} non numérique ou infini',
                (frame[col].notna() & (numeric.isna() | np.isinf(numeric))).sum(), n)
            add(name, f'{col} négatif', (numeric < 0).sum(), n)
            if col in INTEGER:
                add(name, f'{col} non entier', ((numeric.dropna() % 1) != 0).sum(), n)
    if 'train' in tables:
        train = tables['train']
        sales = pd.to_numeric(train['sales'], errors='coerce')
        add('train', 'ventes nulles (zéro, conservées)', sales.eq(0).sum(), len(train))
        # Seuil descriptif par famille : les volumes des familles ne sont pas comparables.
        thresholds = sales.groupby(train['family'], observed=True).quantile(.999)
        limits = train['family'].map(thresholds).astype(float)
        add('train', 'ventes > quantile 99,9 % de leur famille', (sales > limits).sum(), len(train))
        dates = parse_dates(train['date']).dropna().unique()
        if len(dates):
            calendar = pd.date_range(min(dates), max(dates))
            add('train', 'jours absents entre début et fin', len(calendar.difference(dates)), len(calendar))
        expected = train['store_nbr'].nunique() * train['family'].nunique()
        counts = train.groupby('date', observed=True)[['store_nbr', 'family']].size()
        add('train', 'jours avec nombre de lignes différent de magasins × familles',
            counts.ne(expected).sum(), len(counts))
    if 'stores' in tables:
        for name in ('train', 'test', 'transactions'):
            if name in tables:
                add(name, 'magasin absent de stores',
                    (~tables[name]['store_nbr'].isin(tables['stores']['store_nbr'])).sum(), len(tables[name]))
    if {'train', 'test'} <= tables.keys():
        train, test = tables['train'], tables['test']
        add('test', 'dates antérieures ou égales à la fin du train',
            (parse_dates(test['date']) <= parse_dates(train['date']).max()).sum(), len(test))
        add('test', 'id déjà présent dans train', test['id'].isin(train['id']).sum(), len(test))
        add('test', 'famille inconnue du train', (~test['family'].isin(train['family'])).sum(), len(test))
    if {'test', 'sample_submission'} <= tables.keys():
        for left, right in [('test', 'sample_submission'), ('sample_submission', 'test')]:
            add(left, f'id absent de {right}', (~tables[left]['id'].isin(tables[right]['id'])).sum(), len(tables[left]))
    if {'train', 'transactions'} <= tables.keys():
        pairs = tables['train'][['date', 'store_nbr']].drop_duplicates().copy()
        trans = tables['transactions'][['date', 'store_nbr']].copy()
        pairs['date'], trans['date'] = parse_dates(pairs['date']), parse_dates(trans['date'])
        coverage = pd.MultiIndex.from_frame(pairs).isin(pd.MultiIndex.from_frame(trans))
        add('train', 'magasins/jours sans transactions renseignées', (~coverage).sum(), len(pairs))
    return pd.DataFrame(rows)


def missing_calendar_dates(frame):
    dates = parse_dates(frame['date']).dropna().unique()
    return pd.date_range(min(dates), max(dates)).difference(dates) if len(dates) else pd.DatetimeIndex([])
