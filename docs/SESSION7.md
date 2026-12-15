# Session 7 · Intégration et interface de SalesForecastAI

J’ai relié le modèle LightGBM du Sprint 1 à une API FastAPI et à un tableau de bord Streamlit. L’utilisateur choisit un magasin, une famille et une date d’origine. Il consulte l’historique, visualise les quinze jours de prévision dans Plotly et peut télécharger les résultats en CSV.

Le Producer Kafka rejoue les ventes de `train.csv` à une cadence configurable. La sélection du modèle utilisait les ventes jusqu’au 1er juillet 2017 inclus. J’ai donc commencé le replay le 2 juillet. PostgreSQL n’avance la date simulée qu’après réception des 1 782 couples magasin–famille attendus. Les prévisions de chaque origine sont conservées sans réentraînement.

La démonstration des 2 et 3 juillet a traité 5 346 messages, dont 1 782 republications. La base contient 3 564 ventes distinctes et 80 190 prévisions sur trois origines. Pour le magasin 1 à Quito et la famille GROCERY I, les 1 222 unités observées le 2 juillet ont bien alimenté le calcul du lendemain. Les 62 tests ont réussi, dont un parcours complet avec Kafka, PostgreSQL, FastAPI et Streamlit.

Le prochain sprint pourra rapprocher les prévisions archivées des ventes effectivement reçues pour mesurer les erreurs par horizon et suivre une éventuelle dégradation.
