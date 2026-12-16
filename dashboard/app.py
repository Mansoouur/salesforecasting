from datetime import date, timedelta
from html import escape

import pandas as pd
import streamlit as st

from dashboard import api_client as api
from dashboard.components import chart, metrics, number

st.set_page_config(page_title="SalesForecastAI · Ventes", page_icon="📈", layout="wide")
st.html("""<style>
[data-testid="stMainBlockContainer"]{padding:3.6rem 3vw 2rem;max-width:1550px}
[data-testid="stSidebarUserContent"]{padding-top:0rem}
[data-testid="stSidebar"]{border-right:1px solid #e2e8f0}
[data-testid="stSidebar"] [data-baseweb="select"]>div{background:#f1f5f9}
[data-testid="stVerticalBlockBorderWrapper"],[data-testid="stLayoutWrapper"]>div:has(>div>div>.stPlotlyChart){background:white}
.brand{font-size:1.45rem;font-weight:800;letter-spacing:-.8px;color:#0f172a}
.brand b{color:#2563eb}.muted,.kpi small{font-size:.8rem;color:#64748b}
.kpi{background:white;border:1px solid #e2e8f0;border-radius:13px;padding:14px 15px;min-height:116px}
.kpi span{font-weight:550;font-size:.86rem;color:#475569}
.kpi strong{display:block;font-size:clamp(1.35rem,2vw,2rem);letter-spacing:-.8px;margin:.1rem 0}
.eyebrow{color:#1d4ed8;font-weight:650;font-size:.76rem;letter-spacing:1.4px}
.headline{font-weight:740;font-size:1.9rem;letter-spacing:-1px;line-height:1.45}
.stamp{display:inline-block;border:1px solid #bfdbfe;background:#eff6ff;border-radius:8px;padding:8px 12px;color:#1e40af;font-size:.91rem}
</style>""")


def filters(state: dict) -> tuple[dict, date, date, date]:
    available = date.fromisoformat(state["available_date"])
    first = date.fromisoformat(state["start_date"]) - timedelta(days=1)
    minimum = date.fromisoformat(state["history_start"])
    stores = {s["store_nbr"]: s for s in api.get("stores")}
    families = api.get("families")
    if not stores or not families:
        raise api.ApiError("Aucun magasin ou famille disponible.")
    with st.sidebar:
        store = st.selectbox(
            "Magasin", list(stores), format_func=lambda n: f"N° {n} · {stores[n]['city']}"
        )
        family = st.selectbox(
            "Famille de produits",
            families,
            index=families.index("GROCERY I") if "GROCERY I" in families else 0,
        )
        origins = [available - timedelta(days=i) for i in range((available - first).days + 1)]
        origin = st.selectbox(
            "Origine de la prévision", origins, format_func=lambda d: d.strftime("%d/%m/%Y")
        )
        period = st.selectbox(
            "Période historique",
            ["7 derniers jours", "30 derniers jours", "90 derniers jours", "Personnalisée"],
            index=1,
        )
        if period == "Personnalisée":
            dates = st.date_input(
                "Du début à la fin",
                (max(minimum, origin - timedelta(days=29)), origin),
                min_value=minimum,
                max_value=origin,
                format="DD/MM/YYYY",
            )
            if len(dates) != 2:
                st.info("Sélectionnez aussi la date de fin.")
                st.stop()
            start, end = dates
        else:
            start, end = max(minimum, origin - timedelta(days=int(period.split()[0]) - 1)), origin
        st.caption(f"Du {start:%d/%m/%Y} au {end:%d/%m/%Y}")
        st.divider()
        st.caption(f"Simulation · {state['simulation_id']}")
        st.caption(f"Dernière clôture · {available:%d/%m/%Y}")
    return {"store_nbr": store, "family": family}, origin, start, end


def main() -> None:
    with st.sidebar:
        st.html(
            '<div class="brand">SalesForecast<b>AI</b></div><div class="muted">Plateforme intelligente de prévision des ventes</div>'
        )
        st.button("Actualiser", icon=":material/refresh:", type="primary", width="stretch")
    with st.spinner("Chargement des ventes et des prévisions…"):
        state = api.get("simulation/status")
        pair, origin, start, end = filters(state)
        history = pd.DataFrame(api.get("sales/history", **pair, start_date=start, end_date=end))
        recent = api.get(
            "sales/history", **pair, start_date=origin - timedelta(days=14), end_date=origin
        )
        forecast = pd.DataFrame(api.get("forecasts", **pair, forecast_origin=origin))
    left, right = st.columns([3, 1], vertical_alignment="center")
    left.html(f"""<div class="eyebrow">FAVORITA &nbsp; / &nbsp; MAGASIN {pair["store_nbr"]}</div>
        <div class="headline">Ventes et prévisions · {escape(pair["family"])}</div>""")
    available = date.fromisoformat(state["available_date"])
    right.html(f'<div class="stamp">Date simulée &nbsp; <b>{available:%d/%m/%Y}</b></div>')
    if not api.ready():
        st.warning("Inférence indisponible. Les données déjà enregistrées restent consultables.")
    sales, tracking = st.tabs(["Analyse des ventes", "Simulation Kafka"])
    with sales:
        if history.empty:
            st.info("Aucune vente observée sur la période.")
        if forecast.empty:
            st.info("Les prévisions ne sont pas encore disponibles pour cette origine.")
        metrics(history, recent, forecast, start, end, origin)
        with st.container(border=True):
            st.markdown("**Évolution quotidienne**")
            st.plotly_chart(
                chart(history, forecast, origin),
                width="stretch",
                theme=None,
                config={"displaylogo": False, "scrollZoom": True},
            )
        if not forecast.empty:
            table = forecast[["target_date", "horizon", "store_nbr", "family", "predicted_sales"]].copy()
            table.columns = ["Date", "Horizon", "Magasin", "Famille", "Quantité prédite"]
            title, download = st.columns([3, 1], vertical_alignment="center")
            title.markdown("**Détail des 15 prévisions**")
            download.download_button(
                "Exporter en CSV",
                table.to_csv(index=False).encode("utf-8-sig"),
                f"previsions_{pair['store_nbr']}_{origin}.csv",
                "text/csv",
                icon=":material/download:",
                width="stretch",
            )
            table["Horizon"] = "J+" + table.Horizon.astype(str)
            table["Date"] = pd.to_datetime(table.Date).dt.strftime("%d/%m/%Y")
            st.dataframe(
                table,
                hide_index=True,
                width="stretch",
                column_config={"Quantité prédite": st.column_config.NumberColumn(format="%.2f")},
            )
            st.caption(
                f"LightGBM · Version {state['model_version']} · Quantités par famille, en unités."
            )
    with tracking:
        labels = {"initialized": "Initialisée", "in_progress": "En cours", "finished": "Terminée"}
        st.subheader(f"Simulation {state['simulation_id']} · {labels[state['state']]}")
        closed = date.fromisoformat(state["last_complete_date"])
        st.write(
            f"Dernière journée complète le {closed:%d/%m/%Y} · {number(state['expected'])} ventes attendues par jour"
        )
        for col, (field, label) in zip(
            st.columns(4),
            [
                ("received", "Événements reçus"),
                ("inserted", "Ventes intégrées"),
                ("duplicates", "Doublons ignorés"),
                ("rejected", "Rejets"),
            ],
        ):
            col.metric(label, number(state[field]), border=True)
        st.caption(
            "Compteurs du replay depuis l’initialisation. Une période sans message peut correspondre à une pause de la simulation."
        )


try:
    main()
except api.ApiError as error:
    st.error(str(error))
