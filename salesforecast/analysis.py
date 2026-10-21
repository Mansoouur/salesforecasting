"""Statistiques descriptives sur l'historique, sans apprentissage."""

from pathlib import Path

import pandas as pd


def sales_statistics(train):
    """Attend les dates converties ; les mois partiels sont identifiés explicitement."""
    if not pd.api.types.is_datetime64_any_dtype(train['date']):
        raise ValueError('Convertir les dates avec transform_table avant l’analyse.')
    daily = train.groupby('date', observed=True)['sales'].sum().sort_index()
    monthly = daily.resample('MS').agg(['sum', 'mean', 'count'])
    monthly.columns = ['ventes', 'moyenne_jour_observé', 'jours_observés']
    monthly['jours_calendaires'] = monthly.index.days_in_month
    monthly['mois_incomplet'] = monthly['jours_observés'] < monthly['jours_calendaires']
    families = train.groupby('family', observed=True)['sales'].agg(['sum', 'mean']).sort_values('sum', ascending=False)
    stores = train.groupby('store_nbr', observed=True)['sales'].agg(['sum', 'mean']).sort_values('sum', ascending=False)
    summary = pd.Series({
        'lignes': len(train), 'magasins': train['store_nbr'].nunique(),
        'familles': train['family'].nunique(), 'jours_observés': len(daily),
        'ventes_totales': train['sales'].sum(), 'médiane_par_ligne': train['sales'].median(),
        'maximum_par_ligne': train['sales'].max(), 'part_ventes_zéro_pct': train['sales'].eq(0).mean() * 100,
    })
    return {'summary': summary, 'daily': daily, 'monthly': monthly, 'families': families, 'stores': stores}


def plot_sales(stats, output_dir):
    """Un graphique reproductible ; les jours absents ne sont pas remplacés par zéro."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates

    daily = stats['daily'].asfreq('D')
    rolling = daily.rolling(28, min_periods=28).mean()
    fig, ax = plt.subplots(figsize=(12, 5.5), layout='constrained')
    ax.plot(daily.index, daily / 1e6, color='#becbd6', linewidth=.65, label='Total journalier observé')
    ax.plot(rolling.index, rolling / 1e6, color='#245b85', linewidth=1.8, label='Moyenne mobile sur 28 jours complets')
    ax.set(title='Favorita — évolution des ventes historiques', ylabel='Quantités vendues (millions)', xlabel='Date')
    ax.set_ylim(bottom=0)
    ax.set_xlim(daily.index.min(), daily.index.max())
    ticks = pd.date_range(daily.index.min(), daily.index.max(), periods=5)
    ax.set_xticks(ticks)
    ax.xaxis.set_major_formatter(mdates.DateFormatter('%d/%m/%Y'))
    ax.grid(axis='y', alpha=.2)
    ax.legend(loc='upper left', frameon=False)
    summary = stats['summary']
    fig.suptitle(
        f"{int(summary['magasins'])} magasins · {int(summary['familles'])} familles · "
        f"{daily.index.min():%d/%m/%Y}–{daily.index.max():%d/%m/%Y}\n"
        'Source : train.csv ; quantités hétérogènes, pas un chiffre d’affaires', fontsize=10)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / 'ventes_journalieres.png'
    fig.savefig(path, dpi=160)
    plt.close(fig)
    return path
