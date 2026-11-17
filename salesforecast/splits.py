"""Découpage fixé avant sélection ; test final jamais utilisé pour ajuster."""
import pandas as pd


def origin_splits(stride=14):
    if stride < 1:
        raise ValueError('stride doit être positif')
    return {
        'train': pd.date_range('2016-01-01', '2017-04-15', freq=f'{stride}D'),
        'validation': pd.to_datetime(['2017-05-01', '2017-05-16', '2017-06-01', '2017-06-16']),
        'test': pd.to_datetime(['2017-07-01', '2017-07-16', '2017-07-31']),
    }


def check_split(train, validation, test):
    for left, right in ((train, validation), (validation, test)):
        if left.empty or right.empty or left.target_date.max() >= right.target_date.min():
            raise ValueError('Labels temporels superposés ou partition vide')
