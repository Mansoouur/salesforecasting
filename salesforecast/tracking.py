"""Suivi local SQLite par défaut ; registre optionnel, sélection validation."""
import os
from pathlib import Path
import mlflow


def configure(output):
    uri = os.environ.get('MLFLOW_TRACKING_URI', 'sqlite:///' + (Path(output).resolve()/'mlflow.db').as_posix())
    mlflow.set_tracking_uri(uri)
    name = 'SalesForecastAI-Sprint1'
    experiment = mlflow.get_experiment_by_name(name)
    if experiment is None:
        mlflow.create_experiment(name, artifact_location=(Path(output).resolve()/'mlartifacts').as_uri())
    mlflow.set_experiment(name)
    return uri


def best_run():
    experiment = mlflow.get_experiment_by_name('SalesForecastAI-Sprint1')
    if experiment is None:
        raise ValueError('Expérience absente')
    runs = mlflow.search_runs([experiment.experiment_id], filter_string="attributes.status = 'FINISHED'",
                              order_by=['metrics.validation_wape ASC'])
    runs = runs.dropna(subset=['metrics.validation_wape'])
    if runs.empty:
        raise ValueError('Aucune expérience validée')
    return runs.iloc[0].run_id
