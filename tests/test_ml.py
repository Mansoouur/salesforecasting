import copy
import numpy as np
import pandas as pd
import pytest
from salesforecast.features import FeatureBuilder, encode
from salesforecast.evaluation import metrics
from salesforecast.splits import origin_splits, check_split
from salesforecast.model import fit, predict, save, load


@pytest.fixture
def tables():
    dates = pd.date_range('2017-01-01', periods=70)
    train = pd.DataFrame([{'date': d, 'store_nbr': s, 'family': f,
                           'sales': float(i+s), 'onpromotion': i % 3}
                          for i,d in enumerate(dates) for s in (1,2) for f in ('A','B')])
    stores = pd.DataFrame({'store_nbr':[1,2], 'city':['Quito','Cuenca'], 'state':['Pichincha','Azuay'], 'type':['A','B'], 'cluster':[1,2]})
    oil = pd.DataFrame({'date':dates, 'dcoilwtico':np.arange(70, dtype=float)})
    events = pd.DataFrame({'date':[dates[40]]*3, 'locale':['Local','National','Regional'],
                           'locale_name':['Quito','Ecuador','Azuay'], 'transferred':[False,True,False]})
    return {'train':train, 'stores':stores, 'oil':oil, 'holidays_events':events}


def test_sources_unchanged(tables):
    before = copy.deepcopy(tables)
    FeatureBuilder(tables).at('2017-02-10', 1)
    for k in tables:
        pd.testing.assert_frame_equal(tables[k], before[k])


def test_lags_and_rolling(tables):
    frame = FeatureBuilder(tables).at('2017-02-10', 15)
    row = frame.iloc[0]
    assert row.sales_current == 41
    assert row.lag_1 == 40
    assert row.lag_7 == 34
    assert row.lag_14 == 27
    assert row.lag_28 == 13
    assert row.mean_7 == 38
    assert row.mean_14 == 34.5
    assert row.mean_28 == 27.5
    assert row.std_7 == pytest.approx(np.std(np.arange(35,42), ddof=1))


def test_future_mutation_cannot_change_features(tables):
    origin = pd.Timestamp('2017-02-10')
    before = FeatureBuilder(tables).dataset([origin])
    tables['train'].loc[tables['train'].date > origin, ['sales','onpromotion']] = 999999
    tables['oil'].loc[tables['oil'].date > origin, 'dcoilwtico'] = 999999
    after = FeatureBuilder(tables).dataset([origin])
    pd.testing.assert_frame_equal(encode(before)[0], encode(after)[0])
    assert not before.sales.equals(after.sales)


def test_calendar_gap_stays_missing(tables):
    tables['train'] = tables['train'][tables['train'].date.ne('2017-02-09')]
    builder = FeatureBuilder(tables)
    frame = builder.at('2017-02-10', 1)
    assert frame.lag_1.isna().all()
    assert (frame.count_7 == 6).all()
    assert builder.at('2017-02-08', 1).sales.isna().all()


def test_duplicates_rejected(tables):
    tables['train'] = pd.concat([tables['train'],tables['train'].head(1)])
    with pytest.raises(ValueError, match='dupliquée'):
        FeatureBuilder(tables)


def test_oil_no_backfill_and_geographic_events(tables):
    tables['oil'].loc[:45,'dcoilwtico'] = np.nan
    frame = FeatureBuilder(tables).at('2017-02-10', 1)
    assert frame.oil_origin.isna().all()
    assert (frame.events_origin == 1).all()
    tables['oil'].loc[30,'dcoilwtico'] = 42
    assert (FeatureBuilder(tables).at('2017-02-10', 1).oil_origin == 42).all()


@pytest.mark.parametrize('horizon', [0,16,-1])
def test_invalid_horizons(tables, horizon):
    with pytest.raises(ValueError):
        FeatureBuilder(tables).at('2017-02-10', horizon)


def test_horizons_and_baseline(tables):
    frame = FeatureBuilder(tables).dataset(['2017-02-10'])
    assert set(frame.horizon) == set(range(1,16))
    assert ((frame.target_date-frame.origin).dt.days == frame.horizon).all()
    for h in (1,8,15):
        assert frame[frame.horizon.eq(h)].baseline.iloc[0] == 35


def test_temporal_splits():
    splits = origin_splits()
    frames = {k:pd.DataFrame({'target_date':[o+pd.Timedelta(days=h) for o in v for h in range(1,16)]}) for k,v in splits.items()}
    check_split(**frames)
    assert frames['train'].target_date.max() < frames['validation'].target_date.min()
    with pytest.raises(ValueError):
        check_split(frames['train'],frames['train'],frames['test'])


@pytest.mark.parametrize('actual,predicted,expected', [([0,10],[2,8],40),([0,0],[0,0],0),([0,0],[1,0],float('inf'))])
def test_wape(actual,predicted,expected):
    assert metrics(actual,predicted)['wape'] == expected


@pytest.mark.parametrize('actual,predicted', [([],[]),([1],[np.nan]),([1,2],[1])])
def test_metric_invalid_inputs(actual,predicted):
    with pytest.raises(ValueError):
        metrics(actual,predicted)


def test_model_unseen_dates_categories_and_reload(tables,tmp_path):
    builder = FeatureBuilder(tables)
    train = builder.dataset(pd.date_range('2017-02-01','2017-02-04'))
    booster, metadata = fit(train, rounds=5)
    unseen = builder.dataset(['2017-02-20'])
    unseen['family'] = 'NEW'
    values = predict(booster,metadata,unseen)
    assert np.isfinite(values).all() and (values >= 0).all()
    save(booster,metadata,tmp_path)
    restored, meta = load(tmp_path)
    np.testing.assert_array_equal(values,predict(restored,meta,unseen))


def test_identifiers_and_metric_values(tables):
    frame = FeatureBuilder(tables).at('2017-02-10', 1)
    assert pd.api.types.is_integer_dtype(frame.store_nbr)
    assert pd.api.types.is_integer_dtype(frame.horizon)
    assert metrics([1, 3], [2, 1]) == pytest.approx(
        {'wape': 75, 'mae': 1.5, 'rmse': np.sqrt(2.5)})


def test_repeat_training_is_identical(tables):
    frame = FeatureBuilder(tables).dataset(['2017-02-10'])
    a, am = fit(frame, rounds=5)
    b, bm = fit(frame, rounds=5)
    np.testing.assert_array_equal(predict(a, am, frame), predict(b, bm, frame))
