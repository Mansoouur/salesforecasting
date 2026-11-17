"""Expérience reproductible : deux candidats, sélection puis test final unique."""
import hashlib
import json
import platform
from datetime import datetime, timezone
import subprocess
from importlib.metadata import version
from pathlib import Path
import numpy as np
import mlflow
import mlflow.lightgbm

from .features import FeatureBuilder, read_sources
from .splits import origin_splits, check_split
from .model import fit, predict, save, load
from .evaluation import metrics, evaluate, plot_comparison
from .tracking import configure


def hashes(data_dir):
    result = {}
    for path in sorted(Path(data_dir).glob('*.csv')):
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for chunk in iter(lambda: stream.read(1024*1024), b''):
                digest.update(chunk)
        result[path.name] = digest.hexdigest()
    return result


def code_hashes():
    root = Path(__file__).resolve().parents[1]
    paths = [*root.glob('salesforecast/*.py'), *root.glob('tests/*.py'),
             *root.glob('sql/*.sql'), *root.glob('scripts/*'),
             *[root/p for p in ('run_ml.py', 'run_pipeline.py', 'verify_sprint.py',
                                'requirements.txt', 'pytest.ini')]]
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(paths) if p.is_file()}


def train(data_dir, output, stride=14, rounds=180, register=False):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    started = datetime.now(timezone.utc).isoformat()
    before = hashes(data_dir)
    builder = FeatureBuilder(read_sources(data_dir))
    splits = origin_splits(stride)
    print('Construction des partitions', flush=True)
    partitions = {name: builder.dataset(origins) for name, origins in splits.items()}
    check_split(**partitions)
    windows = {k: {'origins': [str(t.date()) for t in v], 'rows': len(partitions[k]),
                    'label_min': str(partitions[k].target_date.min().date()),
                    'label_max': str(partitions[k].target_date.max().date())} for k, v in splits.items()}
    print({k: v['rows'] for k, v in windows.items()}, flush=True)
    configure(output)
    provenance = {'started_at_utc': started, 'rounds': rounds, 'register_requested': register,
                  'python': platform.python_version(),
                  'dependencies': {p: version(p) for p in ['lightgbm', 'pandas', 'numpy', 'mlflow', 'scikit-learn']},
                  'source_sha256': before, 'windows': windows, 'origin_stride': stride,
                  'git_revision': subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip(),
                  'git_dirty': bool(subprocess.run(['git', 'status', '--porcelain'], capture_output=True, text=True).stdout),
                  'code_sha256': code_hashes(),
                  'availability': 'Origin after close; historical promotions/oil/events only; no transactions'}
    best = None
    candidates = []
    for leaves in (31, 63):
        print(f'Entraînement num_leaves={leaves}', flush=True)
        with mlflow.start_run(run_name=f'global-leaves-{leaves}') as run:
            booster, metadata = fit(partitions['train'], leaves=leaves, rounds=rounds)
            metadata.update(provenance)
            metadata['model_version'] = run.info.run_id
            score = metrics(partitions['validation'].sales, predict(booster, metadata, partitions['validation']))
            mlflow.log_params({**metadata['params'], 'rounds': rounds, 'origin_stride': stride, 'model_version': run.info.run_id})
            mlflow.log_dict(provenance, 'provenance.json')
            for source in Path(__file__).resolve().parent.glob('*.py'):
                mlflow.log_artifact(str(source), 'source/salesforecast')
            mlflow.log_artifact('requirements.txt', 'source')
            mlflow.log_artifact('run_ml.py', 'source')
            mlflow.log_metrics({f'validation_{k}': v for k, v in score.items()})
            baseline = metrics(partitions['validation'].sales, partitions['validation'].baseline)
            mlflow.log_metrics({f'baseline_validation_{k}': v for k, v in baseline.items()})
            folder = output/'candidates'/run.info.run_id
            save(booster, metadata, folder)
            mlflow.log_artifacts(str(folder), 'native_model')
            mlflow.lightgbm.log_model(booster, name='model')
            candidates.append({'run_id': run.info.run_id, 'leaves': leaves, **score})
            print(score, flush=True)
            if best is None or score['wape'] < best[0]:
                best = (score['wape'], booster, metadata)
    _, booster, metadata = best
    save(booster, metadata, output/'model')
    reloaded, restored = load(output/'model')
    np.testing.assert_allclose(predict(booster, metadata, partitions['test']), predict(reloaded, restored, partitions['test']), rtol=0, atol=0)
    with mlflow.start_run(run_id=metadata['model_version']):
        for name in ('validation', 'test'):
            frame = partitions[name]
            frame['lightgbm'] = predict(reloaded, restored, frame)
            scores = evaluate(frame)
            scores.to_csv(output/f'{name}_metrics.csv', index=False)
            frame[['origin', 'target_date', 'store_nbr', 'family', 'horizon', 'sales', 'baseline', 'lightgbm']].to_csv(output/f'{name}_predictions.csv', index=False)
            for row in scores.itertuples():
                for metric in ('wape', 'mae', 'rmse'):
                    mlflow.log_metric(f'{name}_{row.model}_{row.horizon}_{metric}', getattr(row, metric))
        plot_comparison(partitions['test'], output/'test_comparison.png')
        for name in ('validation_metrics.csv', 'test_metrics.csv', 'test_comparison.png'):
            mlflow.log_artifact(str(output/name), 'evaluation')
        mlflow.set_tag('selected_on_validation', 'true')
    if register:
        registered = mlflow.register_model(f'runs:/{metadata["model_version"]}/model', 'SalesForecastAI')
        mlflow.MlflowClient().set_registered_model_alias('SalesForecastAI', 'reference', registered.version)
    future = builder.dataset([builder.calendar.max()], labels=False)
    future['prediction'] = predict(reloaded, restored, future)
    future['model_version'] = metadata['model_version']
    future[['origin', 'target_date', 'store_nbr', 'family', 'horizon', 'prediction', 'model_version']].to_csv(output/'forecast.csv', index=False)
    after = hashes(data_dir)
    if before != after:
        raise RuntimeError('Sources modifiées pendant le traitement')
    manifest = {**provenance, 'selected_run': metadata['model_version'], 'candidates': candidates,
                'source_hashes_unchanged': before == after, 'reload_predictions_identical': True,
                'forecast_rows': len(future), 'finished_at_utc': datetime.now(timezone.utc).isoformat(),
                'artifact_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                    for p in sorted(output.glob('*.csv'))},
                'model_sha256': hashlib.sha256((output/'model/model.txt').read_bytes()).hexdigest()}
    (output/'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print(json.dumps(manifest, indent=2), flush=True)
    return manifest
