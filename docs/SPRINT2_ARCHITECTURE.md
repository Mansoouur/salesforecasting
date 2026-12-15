# SalesForecastAI · Architecture de la Session 7

Le tableau de bord n’accède aux données métier que par HTTP. La frontière temporelle s’applique dans PostgreSQL, puis dans les contrôles d’origine de l’API et de l’inférence.

```mermaid
flowchart LR
    CSV["Favorita · train.csv"] --> Init["Initialisation"]
    CSV --> P["Producer Python<br/>fenêtre 2017 et horloge"]
    P -->|"clé simulation et magasin"| K["Kafka KRaft<br/>sales.events · 3 partitions"]
    K --> C["Consumer<br/>Pydantic et dédoublonnage"]
    subgraph PG["PostgreSQL"]
        R["salesforecast.sales<br/>référence du Sprint 1"]
        S["replay.simulations et pairs<br/>date disponible et clés attendues"]
        O["replay.observations"]
        Q["replay.rejections"]
        V["replay.available_sales"]
        F["replay.forecasts<br/>origine, version et horizon"]
        R -->|"avant le début du replay"| V
        S --> V
        O -->|"jusqu'à la dernière clôture"| V
    end
    Init --> R
    Init --> S
    C --> O
    C --> Q
    C --> S
    C -->|"journée complète"| M
    Init -->|"origine initiale"| M
    V --> M["ForecastService<br/>FeatureBuilder et LightGBM"]
    A["Modèle natif du run MLflow<br/>métadonnées et manifeste"] --> M
    X["Magasins, pétrole et événements<br/>connus à l'origine"] --> M
    M --> F
    API["FastAPI"] -->|"POST generate"| M
    S --> API
    F --> API
    V --> API
    API <-->|"HTTP et JSON"| UI["Streamlit et Plotly"]
    S -.->|"attente de la clôture"| P
```

## Clôture d’une journée

```mermaid
sequenceDiagram
    participant P as Producer
    participant K as Kafka
    participant C as Consumer
    participant B as PostgreSQL
    participant M as LightGBM
    participant U as FastAPI et Streamlit
    P->>B: Lire la dernière date disponible
    P->>K: Publier les ventes du jour suivant
    K-->>P: Confirmer les livraisons
    K->>C: Livrer un lot, éventuellement déjà lu
    C->>B: Ouvrir une transaction et verrouiller la simulation
    C->>B: Insérer les ventes inédites, compter les doublons et isoler les conflits
    alt Les 1 782 clés du jour suivant sont présentes
        C->>B: Avancer la date dans la transaction
        C->>M: Calculer les 15 horizons avec les 29 jours disponibles
        M->>B: Insérer les 26 730 prévisions
    else Journée incomplète
        C->>B: Garder la date précédente
    end
    C->>B: COMMIT PostgreSQL
    B-->>C: Transaction confirmée
    C->>K: Valider les offsets
    U->>B: Lire uniquement les données publiées
    P->>B: Vérifier la clôture avant la journée suivante
```

Le schéma décrit un lot. Le Consumer peut clôturer plusieurs jours consécutifs lorsque des messages arrivent en retard. Un échec du calcul annule la transaction du lot. Les lots antérieurs restent acquis. Le Producer peut republier la journée incomplète.

## Contrats et garanties

- Identité stable par UUID v5 sur la simulation, la date métier, le numéro de magasin et la famille. L’horodatage technique UTC est exclu de l’identité.
- Une clé primaire interdit deux ventes du même couple à la même date dans une simulation. Une clé étrangère limite les couples au référentiel initial. La cardinalité complète suffit donc à prouver la couverture des clés. Elle ne prouve pas à elle seule l’exactitude d’une quantité déclarée.
- Les observations contradictoires vont en quarantaine. Les compteurs suivent les livraisons traitées. Un message illisible sans clé attribuable reste dans la quarantaine globale.
- La frontière transactionnelle s’arrête à PostgreSQL. Une panne avant validation des offsets entraîne une possible nouvelle livraison. Les ventes et prévisions ont un effet idempotent. Les compteurs de livraisons et rejets peuvent augmenter lors d’une nouvelle tentative.
- Les prévisions sont versionnées par simulation et origine. Une simulation est liée à un seul modèle. Les deux fenêtres se chevauchent sur les dates cibles sans écrasement.
- Le topic d’essai du vérificateur utilise un suffixe unique. Le Consumer de démonstration reste indépendant.

Voir les [commandes de lancement](../README.md#sprint-2--api-tableau-de-bord-et-replay-kafka) et les [résultats de validation](SPRINT2_REPORT.md).
