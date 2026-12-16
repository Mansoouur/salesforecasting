from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st


def number(value: float, decimals: int = 0) -> str:
    return f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",")


def metrics(
    history: pd.DataFrame,
    recent: list[dict],
    forecast: pd.DataFrame,
    start: date,
    end: date,
    origin: date,
) -> None:
    past = history.sales.sum() if not history.empty else None
    future = forecast.predicted_sales.sum() if len(forecast) == 15 else None
    previous = sum(r["sales"] for r in recent)
    change = (
        None if len(recent) != 15 or not previous or future is None else 100 * (future / previous - 1)
    )
    observed = f"{start:%d/%m/%y} – {end:%d/%m/%y}"
    predicted = f"{origin + timedelta(days=1):%d/%m} – {origin + timedelta(days=15):%d/%m/%Y}"
    cards = [
        ("Ventes observées", number(past) if past is not None else "—", observed),
        (
            "Moyenne / jour",
            number(past / len(history), 1) if past is not None else "—",
            f"{len(history)} jours observés",
        ),
        ("Prévision · 15 jours", number(future) if future is not None else "—", predicted),
        (
            "Prévision / jour",
            number(future / 15, 1) if future is not None else "—",
            "Moyenne de J+1 à J+15",
        ),
        (
            "Variation prévue",
            ("+" if change > 0 else "") + number(change, 1) + " %" if change is not None else "—",
            f"vs. {origin - timedelta(days=14):%d/%m} – {origin:%d/%m/%Y}"
            if change is not None
            else "Comparaison impossible",
        ),
    ]
    for i, (col, (title, value, caption)) in enumerate(zip(st.columns(5, gap="small"), cards)):
        color = ["#1D4ED8", "#1D4ED8", "#047857", "#047857", "#0F172A"][i]
        col.html(f"""<div class="kpi"><span>{title}</span><strong style="color:{color}">{value}</strong>
                     <small>{caption}</small></div>""")


def chart(history: pd.DataFrame, forecast: pd.DataFrame, origin: date) -> go.Figure:
    fig = go.Figure()
    if not history.empty:
        daily = history.assign(date=pd.to_datetime(history.date)).set_index("date").asfreq("D")
        fig.add_trace(
            go.Scatter(
                x=daily.index,
                y=daily.sales,
                name="Ventes observées",
                line={"color": "#2563EB", "width": 2.6},
                mode="lines+markers" if len(daily) <= 90 else "lines",
                marker={"size": 5},
                hovertemplate="%{x|%d/%m/%Y} · %{y} unités<extra>Observé</extra>",
            )
        )
    if not forecast.empty:
        fig.add_trace(
            go.Scatter(
                x=forecast.target_date,
                y=forecast.predicted_sales,
                customdata=forecast.horizon,
                name="Prévisions · J+1 à J+15",
                mode="lines+markers",
                line={"color": "#059669", "width": 2.6, "dash": "dot"},
                marker={"size": 7},
                hovertemplate="%{x|%d/%m/%Y} · J+%{customdata} · %{y} unités<extra>Prévu</extra>",
            )
        )
        fig.add_vrect(
            x0=origin.isoformat(),
            x1=(origin + timedelta(days=15)).isoformat(),
            fillcolor="#10B981",
            opacity=0.06,
            line_width=0,
            layer="below",
        )
    fig.add_vline(x=origin.isoformat(), line_color="#D97706", line_dash="dash", line_width=1.5)
    fig.add_annotation(
        x=origin.isoformat(),
        y=1.09,
        yref="paper",
        showarrow=False,
        text=f"Origine · {origin:%d/%m}",
        font={"color": "#92400E", "size": 12},
    )
    fig.update_layout(
        height=345,
        margin={"l": 76, "r": 22, "b": 10, "t": 44},
        hovermode="closest",
        legend={"orientation": "h", "y": -0.16, "x": 0.5, "xanchor": "center"},
        xaxis={"type": "date", "tickformat": "%d/%m/%y", "showgrid": False},
        yaxis={
            "title": "Quantité (unités)",
            "automargin": True,
            "gridcolor": "#E2E8F0",
            "rangemode": "tozero",
        },
        plot_bgcolor="white",
        paper_bgcolor="white",
        font={"color": "#475569"},
    )
    return fig
