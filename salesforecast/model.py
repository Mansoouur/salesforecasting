"""Entraînement, sérialisation native LightGBM et inférence indépendante."""
import json
from pathlib import Path
import numpy as np
import lightgbm as lgb
from .features import encode


def fit(train, leaves=31, rounds=180):
    x, categories = encode(train)
    params = dict(objective='regression_l1', learning_rate=.05, num_leaves=leaves,
                  min_data_in_leaf=80, feature_fraction=.9, seed=42,
                  deterministic=True, force_col_wise=True, num_threads=4, verbosity=-1)
    booster = lgb.train(params, lgb.Dataset(x, label=train.sales), num_boost_round=rounds)
    return booster, {'categories': categories, 'features': list(x.columns), 'params': params, 'rounds': rounds}


def predict(booster, metadata, frame):
    x, _ = encode(frame, metadata['categories'])
    values = np.maximum(booster.predict(x[metadata['features']], num_threads=4), 0)
    if not np.isfinite(values).all():
        raise ValueError('Prédictions non finies')
    return values


def save(booster, metadata, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    booster.save_model(str(folder/'model.txt'))
    (folder/'metadata.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')


def load(folder):
    folder = Path(folder)
    return lgb.Booster(model_file=str(folder/'model.txt')), json.loads((folder/'metadata.json').read_text(encoding='utf-8'))
