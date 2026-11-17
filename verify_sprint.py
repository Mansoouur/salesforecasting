"""Validation indépendante des exports, modèles, MLflow et PostgreSQL facultatif."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import numpy as np
import pandas as pd
import mlflow
import mlflow.lightgbm
from salesforecast.data import DEFAULT_DATA_DIR
from salesforecast.training import hashes, code_hashes
from salesforecast.tracking import configure


def independent_metrics(y, p):
    y, p = np.asarray(y, dtype='float64'), np.asarray(p, dtype='float64')
    assert len(y) and np.isfinite(y).all() and np.isfinite(p).all()
    assert (y >= 0).all() and (p >= 0).all()
    error = p - y
    denom = np.abs(y).sum()
    return dict(wape=100*np.abs(error).sum()/denom if denom else (0 if not error.any() else float('inf')),
                mae=np.abs(error).mean(), rmse=np.sqrt(np.square(error).mean()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=Path('outputs/sprint1'))
    parser.add_argument('--data-dir', type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument('--repeat-dir', type=Path)
    args = parser.parse_args()
    folder = args.output_dir
    manifest = json.loads((folder/'manifest.json').read_text())
    assert hashes(args.data_dir) == manifest['source_sha256']
    configure(folder)
    client = mlflow.MlflowClient()
    run = client.get_run(manifest['selected_run'])
    assert run.info.status == 'FINISHED'
    assert run.info.run_id == min(manifest['candidates'], key=lambda c: c['wape'])['run_id']
    for candidate in manifest['candidates']:
        tracked = client.get_run(candidate['run_id'])
        for metric in ('wape', 'mae', 'rmse'):
            np.testing.assert_allclose(tracked.data.metrics['validation_'+metric], candidate[metric], rtol=1e-9)
        assert int(tracked.data.params['num_leaves']) == candidate['leaves']
    assert client.list_artifacts(run.info.run_id, 'native_model')
    registry_version = None
    if manifest.get('register_requested', True):
        versions = client.search_model_versions("name='SalesForecastAI'")
        matching = [v for v in versions if v.run_id == run.info.run_id]
        assert matching, 'Selected model absent from registry'
        registry_version = matching[0].version
    tracked_model = mlflow.lightgbm.load_model(f'runs:/{run.info.run_id}/model')
    from salesforecast.features import FeatureBuilder, read_sources
    from salesforecast.model import load, predict
    from salesforecast.splits import origin_splits, check_split
    local, metadata = load(folder/'model')
    assert metadata['model_version'] == manifest['selected_run']
    builder = FeatureBuilder(read_sources(args.data_dir))
    windows = origin_splits(manifest['origin_stride'])
    split_labels = {k: pd.DataFrame({'target_date': [o+pd.Timedelta(days=h) for o in origins for h in range(1,16)]}) for k,origins in windows.items()}
    check_split(**split_labels)
    summaries = {}
    for split in ('validation', 'test'):
        predictions = pd.read_csv(folder/f'{split}_predictions.csv', parse_dates=['origin','target_date'])
        scores = pd.read_csv(folder/f'{split}_metrics.csv')
        expected = builder.dataset(windows[split])
        keys = ['origin','target_date','store_nbr','family','horizon']
        assert not predictions.duplicated(keys).any()
        pd.testing.assert_frame_equal(predictions[keys], expected[keys], check_dtype=False, check_categorical=False)
        np.testing.assert_allclose(predictions.sales, expected.sales, rtol=1e-7, atol=1e-5)
        np.testing.assert_allclose(predictions.baseline, expected.baseline, rtol=1e-7, atol=1e-5)
        np.testing.assert_allclose(predictions.lightgbm, predict(local, metadata, expected), rtol=1e-12, atol=1e-10)
        np.testing.assert_array_equal(predict(local, metadata, expected), predict(tracked_model, metadata, expected))
        assert set(predictions.horizon) == set(range(1,16))
        assert len(scores) == 32
        for model in ('baseline', 'lightgbm'):
            for horizon, group in [('global', predictions), *predictions.groupby('horizon')]:
                actual = independent_metrics(group.sales, group[model])
                row = scores[(scores.model == model) & (scores.horizon == str(horizon))]
                assert len(row) == 1 and row.rows.iloc[0] == len(group)
                for metric, value in actual.items():
                    np.testing.assert_allclose(value, row[metric].iloc[0], rtol=1e-7, atol=1e-5)
                    np.testing.assert_allclose(value, run.data.metrics[f'{split}_{model}_{horizon}_{metric}'], rtol=1e-7, atol=1e-5)
                if horizon == 'global':
                    summaries[split+'_'+model] = actual
        if args.repeat_dir:
            other = pd.read_csv(args.repeat_dir/f'{split}_predictions.csv', parse_dates=['origin','target_date'])
            pd.testing.assert_frame_equal(predictions, other, check_exact=True)
    forecast = pd.read_csv(folder/'forecast.csv', parse_dates=['origin','target_date'])
    expected = builder.dataset([builder.calendar.max()], labels=False)
    assert len(forecast) == len(expected) and not forecast.duplicated(['origin','store_nbr','family','horizon']).any()
    assert forecast.model_version.eq(manifest['selected_run']).all()
    assert ((forecast.target_date-forecast.origin).dt.days == forecast.horizon).all()
    np.testing.assert_allclose(forecast.prediction, predict(local,metadata,expected),rtol=1e-12,atol=1e-10)
    assert np.isfinite(forecast.prediction).all() and (forecast.prediction >= 0).all()
    for name, digest in manifest.get('artifact_sha256', {}).items():
        assert hashlib.sha256((folder/name).read_bytes()).hexdigest() == digest
    evidence = {'verified_at_utc': datetime.now(timezone.utc).isoformat(),
                'verification_git_revision': subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
                'verification_git_dirty': bool(subprocess.check_output(['git','status','--porcelain'],text=True)),
                'code_sha256': code_hashes(), 'training_git_revision': manifest['git_revision'],
                'training_git_dirty': manifest['git_dirty'], 'source_hashes_verified': True,
                'mlflow_run_id': run.info.run_id, 'mlflow_model_reload_identical': True,
                'registry_reference_version': registry_version,
                'metrics_independently_recomputed': ['wape','mae','rmse','global','J+1..J+15'],
                'repeat_training_predictions_identical': bool(args.repeat_dir),
                'metrics': summaries, 'forecast_rows': len(forecast), 'postgres': 'not_checked'}
    if os.environ.get('DATABASE_URL'):
        from salesforecast.database import connect, initialize, save_forecasts, query_forecasts
        with connect() as conn:
            initialize(conn)
            run_id = save_forecasts(conn,forecast,metadata)
            assert run_id == save_forecasts(conn,forecast,metadata)
            restored = query_forecasts(conn,run_id)
            assert len(restored) == len(forecast)
            keys = ['store_nbr','family','horizon']
            np.testing.assert_array_equal(restored.sort_values(keys).prediction,forecast.sort_values(keys).prediction)
            counts = {name:conn.execute(f'SELECT count(*) FROM salesforecast.{name}').fetchone()[0]
                      for name in ['stores','families','sales','model_versions','forecast_runs','forecasts']}
            assert counts['sales'] == int(builder.sales.count().sum())
            evidence.update(postgres='verified', database_run_id=run_id, database_counts=counts)
    (folder/'verification.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')
    print(json.dumps(evidence,indent=2))


if __name__ == '__main__':
    main()
