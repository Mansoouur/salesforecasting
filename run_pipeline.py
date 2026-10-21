"""Exécution du chargement, des contrôles, des transformations et de l'analyse Favorita."""

import argparse
import sys
from pathlib import Path

import pandas as pd

from salesforecast.analysis import plot_sales, sales_statistics
from salesforecast.data import DEFAULT_DATA_DIR, describe_tables, load_data, transform_table
from salesforecast.quality import missing_calendar_dates, quality_checks


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('step', choices=['load', 'quality', 'analysis', 'transform', 'all'])
    parser.add_argument('--data-dir', type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument('--output-dir', type=Path, default=Path(__file__).resolve().parent / 'outputs')
    args = parser.parse_args()
    pd.set_option('display.width', 160)
    pd.set_option('display.float_format', lambda value: f'{value:,.4f}')
    tables = load_data(args.data_dir)
    print(f'Source : {args.data_dir.resolve()}')
    if args.step in ('load', 'all'):
        print('\nCHARGEMENT — dimensions et mémoire des DataFrames')
        print(describe_tables(tables).to_string(index=False))
        for name, frame in tables.items():
            print(f'{name} : ' + ', '.join(f'{col}={dtype}' for col, dtype in frame.dtypes.items()))
    if args.step in ('quality', 'all'):
        print('\nQUALITÉ — aucune suppression ni correction automatique')
        checks = quality_checks(tables)
        issues = checks[checks['nombre'] > 0]
        print(issues.to_string(index=False) if len(issues) else 'Aucun signal détecté.')
        print(f"{len(checks)} contrôles ; {(checks['nombre'] == 0).sum()} avec un compte nul.")
        for label in ('doublons exacts excédentaires', 'doublons de clé excédentaires',
                      'dates invalides hors valeurs manquantes', 'sales négatif', 'magasin absent de stores'):
            count = checks.loc[checks['contrôle'] == label, 'nombre'].sum()
            print(f'{label} (toutes tables concernées) : {count}')
        print('Dates absentes :', ', '.join(d.strftime('%Y-%m-%d') for d in missing_calendar_dates(tables['train'])))
        print('Les zéros et les valeurs au-dessus du quantile sont des signaux, pas des erreurs prouvées.')
        print('Les événements peuvent partager une date. Les transactions sont au grain magasin/jour.')
    if args.step in ('transform', 'all'):
        print('\nTRANSFORMATIONS — en mémoire, CSV originaux préservés')
        for name, frame in tables.items():
            transformed = transform_table(frame)
            order = [col for col in ('date', 'store_nbr', 'family', 'id') if col in transformed]
            ordered = transformed.set_index(order).index.is_monotonic_increasing if order else True
            if len(transformed) != len(frame) or transformed.isna().sum().sum() != frame.isna().sum().sum():
                raise AssertionError(f'{name} : lignes ou valeurs manquantes modifiées.')
            if 'sales' in frame and abs(transformed['sales'].sum() - frame['sales'].sum()) > 1e-6:
                raise AssertionError(f'{name} : somme des ventes modifiée.')
            print(f'{name}: {len(frame):,} -> {len(transformed):,} lignes ; tri vérifié={ordered} ; manquants conservés')
            print('  ' + ', '.join(f'{col}={dtype}' for col, dtype in transformed.dtypes.items()))
        print('Vérification terminée : ni imputation, ni suppression, ni export de copie du dataset.')
    if args.step in ('analysis', 'all'):
        print('\nANALYSE — uniquement les ventes historiques de train.csv')
        stats = sales_statistics(transform_table(tables['train']))
        print(stats['summary'].to_string())
        print('\nCinq premières familles (sum=quantités cumulées ; mean=moyenne par ligne)')
        print(stats['families'].head().to_string())
        print('\nCinq premiers magasins')
        print(stats['stores'].head().to_string())
        print('\nDerniers mois : attention au mois d’août 2017 partiel')
        print(stats['monthly'].tail(8).to_string())
        print('\nGraphique :', plot_sales(stats, args.output_dir).resolve())


if __name__ == '__main__':
    main()
