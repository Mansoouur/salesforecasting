"""Features directes multi-horizon, connues à la clôture de l'origine."""
import numpy as np
import pandas as pd

from .data import load_data, transform_table

KEY = ['date', 'store_nbr', 'family']
CATEGORIES = ['store_nbr', 'family', 'city', 'state', 'type', 'cluster']


def read_sources(data_dir):
    return {k: transform_table(v) for k, v in load_data(
        data_dir, names=['train', 'stores', 'oil', 'holidays_events']).items()}


class FeatureBuilder:
    """Matrices quotidiennes compactes ; expansion limitée aux origines demandées.

    lag_k = ventes à t-k ; sales_current = ventes à t (clôture connue).
    Rolling inclut t, jamais t+1. Les absences restent NaN.
    """
    def __init__(self, tables):
        train = tables['train'].copy()
        if train[KEY].isna().any().any() or train.duplicated(KEY).any():
            raise ValueError('Clé de ventes absente ou dupliquée')
        if (train.sales.dropna() < 0).any() or np.isinf(train.sales).any():
            raise ValueError('Ventes invalides')
        stores = tables['stores'].copy()
        if stores.store_nbr.duplicated().any():
            raise ValueError('Magasins dupliqués')
        self.calendar = pd.date_range(train.date.min(), train.date.max())
        self.sales = train.pivot(index='date', columns=['store_nbr', 'family'], values='sales').reindex(self.calendar)
        self.promos = train.pivot(index='date', columns=['store_nbr', 'family'], values='onpromotion').reindex(self.calendar)
        self.pairs = self.sales.columns.to_frame(index=False).merge(stores, on='store_nbr', validate='many_to_one')
        if len(self.pairs) != self.sales.shape[1]:
            raise ValueError('Magasin inconnu')
        oil = tables['oil'].copy().sort_values('date')
        if oil.date.duplicated().any():
            raise ValueError('Pétrole dupliqué')
        self.oil = oil.set_index('date').dcoilwtico
        self.events = tables['holidays_events'].copy()

    def at(self, origin, horizon):
        origin = pd.Timestamp(origin)
        if horizon not in range(1, 16):
            raise ValueError('Horizon attendu : 1 à 15')
        if origin not in self.calendar:
            raise ValueError('Origine hors historique')
        target = origin + pd.Timedelta(days=horizon)
        result = self.pairs.copy()
        result['origin'] = origin
        result['target_date'] = target
        result['horizon'] = horizon
        result['sales_current'] = self.sales.loc[origin].to_numpy()
        for lag in (1, 7, 14, 28):
            result[f'lag_{lag}'] = self.sales.reindex([origin - pd.Timedelta(days=lag)]).iloc[0].to_numpy()
        for window in (7, 14, 28):
            past = self.sales.loc[origin - pd.Timedelta(days=window-1):origin]
            result[f'mean_{window}'] = past.mean().to_numpy()
            result[f'std_{window}'] = past.std().to_numpy()
            result[f'count_{window}'] = past.count().to_numpy()
        result['trend'] = result.mean_7 - result.mean_28
        result['promotion_current'] = self.promos.loc[origin].to_numpy()
        result['promotion_mean_7'] = self.promos.loc[origin-pd.Timedelta(days=6):origin].mean().to_numpy()
        known_oil = self.oil.loc[:origin].dropna()
        result['oil_origin'] = known_oil.iloc[-1] if len(known_oil) else np.nan
        result['dayofweek'] = target.dayofweek
        result['month'] = target.month
        result['day'] = target.day
        result['weekend'] = int(target.dayofweek >= 5)
        result['payday'] = int(target.day == 15 or target.is_month_end)
        result['year'] = target.year
        # Événements observés à l'origine seulement : aucun calendrier révisé futur supposé connu.
        events = self.events[self.events.date.eq(origin) & ~self.events.transferred.astype(bool)]
        result['events_origin'] = 0
        for event in events.itertuples():
            applies = ((event.locale == 'National') | ((event.locale == 'Regional') & result.state.eq(event.locale_name))
                       | ((event.locale == 'Local') & result.city.eq(event.locale_name)))
            result['events_origin'] += np.asarray(applies, dtype='int16')
        # Dernier jour de même semaine connu à t, même pour J+8..J+15.
        seasonal_date = target - pd.Timedelta(days=7 * int(np.ceil(horizon / 7)))
        seasonal = self.sales.reindex([seasonal_date]).iloc[0].to_numpy()
        result['baseline'] = pd.Series(seasonal).fillna(result.mean_7).fillna(0).clip(lower=0)
        result['sales'] = self.sales.reindex([target]).iloc[0].to_numpy()
        for col in result.select_dtypes('number').columns.difference(['store_nbr', 'cluster', 'horizon']):
            result[col] = result[col].astype('float32')
        result['store_nbr'] = result.store_nbr.astype('int32')
        result['cluster'] = result.cluster.astype('int32')
        result['horizon'] = result.horizon.astype('int8')
        return result

    def dataset(self, origins, labels=True):
        result = pd.concat([self.at(t, h) for t in origins for h in range(1, 16)], ignore_index=True)
        return result.dropna(subset=['sales']).reset_index(drop=True) if labels else result


EXCLUDED = {'origin', 'target_date', 'sales', 'baseline'}


def encode(frame, categories=None):
    x = frame.drop(columns=list(EXCLUDED), errors='ignore').copy()
    # Preserve the categorical vocabulary of existing Sprint 1 models.
    # Public identifiers stay integers; this representation is internal only.
    for col in ('store_nbr', 'cluster'):
        x[col] = x[col].astype('float32')
    if categories is None:
        categories = {c: sorted(x[c].astype(str).unique().tolist()) for c in CATEGORIES}
    for col, values in categories.items():
        strings = x[col].astype(str)
        x[col] = pd.Categorical(strings.where(strings.isin(values)), categories=values)
    return x, categories
