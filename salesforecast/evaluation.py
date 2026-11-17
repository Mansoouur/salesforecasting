"""Métriques en quantités ; WAPE exprimé en pourcentage."""
import numpy as np
import pandas as pd


def metrics(actual, predicted):
    y, p = np.asarray(actual, dtype=float), np.asarray(predicted, dtype=float)
    if y.shape != p.shape or not y.size or not np.isfinite(y).all() or not np.isfinite(p).all():
        raise ValueError('Vecteurs non vides, finis et de même taille requis')
    error = np.abs(y-p)
    denominator = np.abs(y).sum()
    return {'wape': float(100 * error.sum()/denominator) if denominator else (0.0 if error.sum() == 0 else float('inf')),
            'mae': float(error.mean()), 'rmse': float(np.sqrt(np.mean((y-p)**2)))}


def evaluate(frame):
    rows = []
    for model in ('baseline', 'lightgbm'):
        for horizon, group in [('global', frame), *frame.groupby('horizon')]:
            rows.append({'model': model, 'horizon': str(horizon), 'rows': len(group), **metrics(group.sales, group[model])})
    return pd.DataFrame(rows)


def plot_comparison(frame, path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates
    daily = frame.groupby('target_date')[['sales', 'baseline', 'lightgbm']].sum()
    fig, axes = plt.subplots(2, 1, figsize=(11, 8), layout='constrained')
    colors = {'sales':'#333333', 'baseline':'#b35b00', 'lightgbm':'#1263a0'}
    for column, label, style in [('sales','Réel','-'),('baseline','Baseline','--'),('lightgbm','LightGBM','-')]:
        axes[0].plot(daily.index, daily[column], style, color=colors[column], label=label)
    axes[0].legend()
    axes[0].xaxis.set_major_formatter(mdates.DateFormatter('%d/%m/%Y'))
    axes[0].set(title='Test final — quantités agrégées sur 54 magasins et 33 familles', ylabel='Quantités vendues')
    scores = evaluate(frame)
    scores = scores[scores.horizon.ne('global')].copy()
    scores['horizon'] = scores.horizon.astype(int)
    for model, marker in [('baseline','s'),('lightgbm','o')]:
        selected = scores[scores.model.eq(model)].sort_values('horizon')
        axes[1].plot(selected.horizon,selected.wape,marker=marker,color=colors[model],label=model)
    axes[1].legend()
    axes[1].set(ylabel='WAPE (%)', xlabel='Horizon (jours)', ylim=(0, None))
    fig.savefig(path, dpi=150)
    plt.close(fig)
