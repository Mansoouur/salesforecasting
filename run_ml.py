"""CLI Sprint 1 : entraînement, inférence et persistance séparés."""
import argparse
from pathlib import Path
import pandas as pd
from salesforecast.data import DEFAULT_DATA_DIR


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['train', 'predict', 'db-init', 'db-sync', 'db-save', 'db-query', 'best-run'])
    parser.add_argument('--data-dir', type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument('--output-dir', type=Path, default=Path('outputs/sprint1'))
    parser.add_argument('--model-dir', type=Path)
    parser.add_argument('--origin', default='2017-08-15')
    parser.add_argument('--stride', type=int, default=14)
    parser.add_argument('--rounds', type=int, default=180)
    parser.add_argument('--register', action='store_true')
    parser.add_argument('--run-id')
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    model_dir = args.model_dir or args.output_dir/'model'
    if args.command == 'train':
        from salesforecast.training import train
        train(args.data_dir, args.output_dir, args.stride, args.rounds, args.register)
    elif args.command == 'predict':
        from salesforecast.features import FeatureBuilder, read_sources
        from salesforecast.model import load, predict
        booster, metadata = load(model_dir)
        frame = FeatureBuilder(read_sources(args.data_dir)).dataset([args.origin], labels=False)
        frame['prediction'] = predict(booster, metadata, frame)
        frame['model_version'] = metadata['model_version']
        frame[['origin','target_date','store_nbr','family','horizon','prediction','model_version']].to_csv(args.output_dir/'forecast.csv', index=False)
        print(f'{len(frame)} prévisions enregistrées')
    elif args.command == 'best-run':
        from salesforecast.tracking import configure, best_run
        configure(args.output_dir)
        print(best_run())
    else:
        from salesforecast.database import connect, initialize, sync_data, save_forecasts, query_forecasts
        with connect() as conn:
            initialize(conn)
            if args.command == 'db-sync':
                from salesforecast.data import load_data, transform_table
                tables = load_data(args.data_dir, names=['train','stores'])
                sync_data(conn, transform_table(tables['stores']), transform_table(tables['train']))
            elif args.command == 'db-save':
                import json
                frame = pd.read_csv(args.output_dir/'forecast.csv', parse_dates=['origin','target_date'])
                metadata = json.loads((model_dir/'metadata.json').read_text(encoding='utf-8'))
                print(save_forecasts(conn, frame, metadata))
            elif args.command == 'db-query':
                if not args.run_id:
                    parser.error('--run-id requis')
                query_forecasts(conn, args.run_id).to_csv(args.output_dir/'database_forecasts.csv', index=False)


if __name__ == '__main__':
    main()
