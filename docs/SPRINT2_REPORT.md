# SalesForecastAI · Rapport du Sprint 2, Session 7

**Bilan du 15 décembre 2026 — Sprint 2 implémenté et vérifié en local sous Windows.** La chaîne a rejoué deux journées Favorita sur Apache Kafka, conservé 3 564 ventes distinctes malgré 1 782 republications et produit 80 190 prévisions pour trois origines. Les 62 tests ont réussi. [Résultats Pytest](pytest_sprint2.xml) · [Contrôles de bout en bout](verification_sprint2.json) · [Fin de période](verification_sprint2_end.json) · [Résumé pour Teams](SESSION7.md).

## 1. Contexte et objectif

Le Sprint 1 prévoyait les ventes en traitement par lots. La Session 7 devait permettre à un utilisateur de choisir un magasin et une famille, de consulter les ventes disponibles et les horizons J+1 à J+15, et d’observer la progression d’un replay Kafka idempotent. Le résultat porte sur des quantités, parfois fractionnaires. La simulation utilise les données réelles de Favorita.

## 2. Audit avant modification

La branche `main` était propre au commit `262ec2f`. Le dépôt contenait les modules de préparation et de qualité, l’analyse, les découpages, l’apprentissage, l’évaluation, MLflow, la persistance, trois commandes principales et les tests. Les sept fichiers locaux, la base de suivi MLflow, les exports et le modèle natif étaient présents. Les empreintes de `train.csv` et `model.txt` correspondaient au [manifeste](manifest.json). `test.csv` comporte les dates et les promotions Kaggle sans colonne `sales`.

La première exécution de `python -m pytest -q -rs` a donné 29 réussites et un test PostgreSQL ignoré en 24,28 s faute de `DATABASE_URL`. Docker Desktop était arrêté. Python 3.14.5, les dépendances du Sprint 1, FastAPI, Streamlit et confluent-kafka étaient déjà disponibles. Plotly a été ajouté. Les versions directes sont fixées dans [requirements.txt](../requirements.txt). Le venv existant hérite des bibliothèques système. La résolution de pip avec `--dry-run --ignore-installed` et `pip check` a réussi. Une réinstallation intégrale dans un environnement vierge n’a pas été effectuée pour cette session.

Le schéma `salesforecast` conserve `stores`, `families`, `sales`, `model_versions`, `forecast_runs` et `forecasts`. La clé de vente est le triplet date, magasin et famille. Le Sprint 1 impose déjà une origine unique par version de modèle et une date cible égale à l’origine augmentée de l’horizon. Plusieurs simulations de la même origine auraient partagé cet identifiant. La migration additive du Sprint 2 les sépare sans changer les modules ni la migration historiques.

| Partition du modèle sélectionné | Origines | Dernière cible utilisée | Exemples |
| --- | --- | --- | ---: |
| Apprentissage | 01/01/2016 au 07/04/2017, pas de 14 jours | 22/04/2017 | 907 038 |
| Validation et sélection | 01/05, 16/05, 01/06 et 16/06/2017 | 01/07/2017 | 106 920 |
| Test glissant | 01/07, 16/07 et 31/07/2017 | 15/08/2017 | 80 190 |

**Décision de calendrier.** La sélection à 63 feuilles s’appuie sur des cibles allant jusqu’au 1er juillet inclus. Une origine au 30 juin utiliserait une sélection qui a déjà bénéficié d’une information du lendemain. La première origine admissible est le soir du 1er juillet, le replay commence le 2 juillet. Les 45 journées possibles appartiennent à la période de test historique. Elles ne constituent donc pas un nouveau jeu d’évaluation indépendant.

Les WAPE de 17,7330 % pour la baseline et 16,0012 % pour LightGBM, soit 9,77 % d’amélioration relative, proviennent des [mesures du Sprint 1](verification.json). Aucun nouveau score de performance prédictive n’est revendiqué ici.

## 3. Architecture et organisation du dépôt

Le [diagramme Mermaid et la séquence de clôture](SPRINT2_ARCHITECTURE.md) détaillent les échanges. Le Producer et le Consumer sont des processus distincts. PostgreSQL détermine la date visible. Le service d’inférence est appelé à l’initialisation, à la clôture et par le POST. La couche de lecture de FastAPI utilise `repository.py`. Streamlit interroge exclusivement l’API.

Arborescence des éléments du Sprint 2, avec les points d’entrée historiques pour repère. Le signe + désigne un ajout, le signe ~ une modification. Les autres preuves et modules du Sprint 1 restent inchangés.

```text
.
├── ~ README.md, .env.example, .gitignore, requirements.txt, pytest.ini
├── + docker-compose.sprint2.yml
├── + .streamlit/config.toml
├── run_ml.py, run_pipeline.py, verify_sprint.py
├── salesforecast/
│   ├── data.py, analysis.py, quality.py, splits.py, features.py, model.py
│   ├── training.py, evaluation.py, tracking.py, database.py, __init__.py
│   ├── + config.py, repository.py, forecast_service.py
│   ├── + api/{__init__,main,schemas}.py
│   └── + streaming/{__init__,schemas,producer,consumer}.py
├── + dashboard/{__init__,api_client,app,components}.py
├── sql/
│   ├── 001_initial.sql
│   └── + 002_sprint2.sql
├── scripts/
│   ├── build_sprint_report.py, local_postgres.ps1
│   └── + initialize_simulation.py, run_producer.py, run_consumer.py, verify_sprint2.py
├── tests/
│   ├── test_database.py, test_ml.py, test_pipeline.py
│   ├── + conftest.py, test_api.py, test_consumer.py, test_producer.py
│   └── + test_dashboard.py, test_forecast_service.py, test_simulation.py, test_integration_sprint2.py
└── docs/
    ├── + SPRINT2_REPORT.md, SPRINT2_ARCHITECTURE.md, SESSION7.md
    ├── + verification_sprint2.json, verification_sprint2_end.json, pytest_sprint2.xml
    └── + proofs/{01-swagger,02-dashboard,03-kafka,04-tests-postgres}.png
```

## 4. Stockage et isolation temporelle

L’initialisation utilise `database.initialize` et le verrou transactionnel du Sprint 1. Elle applique [002_sprint2.sql](../sql/002_sprint2.sql) puis remplit une référence vide par COPY et insertion. Le volume de référence contient 3 000 888 lignes, 54 magasins et 33 familles. Un fichier source différent de l’empreinte du modèle est refusé. Sur une base préremplie, le contrôle de cardinalité suppose que la référence existante est fiable et immuable.

| Objet PostgreSQL | Rôle |
| --- | --- |
| `replay.simulations` | Dates de début, fin et clôture, compteurs, taille de journée et version liée à `salesforecast.model_versions` |
| `replay.pairs` | Ensemble figé des couples autorisés à l’origine initiale |
| `replay.observations` | Ventes Kafka, identité unique, horodatages et contrainte sur la clé métier |
| `replay.progress` | Vue des dates reçues, effectifs, complétude et publication |
| `replay.available_sales` | Union de la référence strictement antérieure au replay et des observations reçues jusqu’à la dernière clôture |
| `replay.rejections` | Motif, octets originaux et date de rejet, y compris pour un JSON illisible |
| `replay.forecasts` | Origine, cible, horizon, simulation, série, valeur, version et date de génération |

Les index couvrent les séries par magasin et famille, les dates des événements et les cibles. L’historique et l’inférence passent par la vue bornée. Un jour reçu en avance reste masqué jusqu’à la clôture de tous ses prédécesseurs. La clé des prévisions inclut l’origine. Les prévisions du 10 juillet calculées les 1er, 2 et 3 juillet coexistent.

## 5. Kafka, horloge et idempotence

Le Producer charge uniquement la plage sélectionnée de `train.csv` par blocs, la trie et contrôle le nombre et l’unicité des clés de la journée. Chaque JSON version 1 contient `event_id`, `simulation_id`, `event_type`, `event_date`, `store_nbr`, `family`, `sales`, `onpromotion`, `produced_at` et `schema_version`. L’UUID v5 est déterministe. La clé Kafka répartit les magasins sur trois partitions. L’horloge distingue la date métier de publication logique et l’heure UTC d’émission. Elle attend à la fois la cadence configurée et la confirmation de la clôture en base. Après 120 s sans clôture, le Producer s’arrête explicitement. Une relance reprend au premier jour incomplet.

Le Consumer désérialise avec Pydantic en mode strict, contrôle l’identité, la période, les clés autorisées et les valeurs finies non négatives. Il verrouille les simulations dans un ordre stable. Pour une clé connue, une répétition à valeurs égales augmente le compteur de doublons. Une quantité ou une promotion différente déclenche un rejet `conflicting_values`. Une clé primaire, l’unicité de l’identifiant et `ON CONFLICT DO NOTHING` assurent une seconde protection SQL.

Les 1 782 clés distinctes possibles sont fixées par une clé étrangère. Le Consumer avance donc uniquement à 1 782 observations validées pour le prochain jour attendu. La clôture et l’écriture des prévisions se font dans la même transaction que le dernier lot. Les offsets sont confirmés de manière synchrone après le commit PostgreSQL. Un incident entre les deux validations peut relivrer des messages. La livraison est **au moins une fois**, avec effet idempotent sur les ventes et les prévisions. Les compteurs mesurent les tentatives traitées. Aucune garantie distribuée « exactly once » n’est revendiquée.

## 6. Réutilisation de LightGBM

Le run MLflow `9f8be5ab820c4af7821e3b3996b1be7b` fournit le Booster natif et les métadonnées. L’expérience d’origine s’appelle `SalesForecastAI-Sprint1`. La version de registre historique est 1. L’inférence utilise `model.load` en cache par processus, vérifie l’empreinte du Booster, le run, l’ordre des 32 variables et les vocabulaires catégoriels. Elle fonctionne sans serveur MLflow actif.

Pour une clôture t, la requête lit t−28 à t inclus. `transform_table`, `FeatureBuilder.dataset(labels=False)`, `model.predict` et `encode` restent ceux de l’entraînement. Les retards 1, 7, 14 et 28, les fenêtres de 7, 14 et 28 jours, leurs écarts-types et effectifs, la tendance et les promotions sont recalculés. Les événements et le pétrole sont bornés à t. Seul le calendrier déterministe est projeté sur la cible. Le modèle reste fixe. Chaque origine complète fournit 54 × 33 × 15 = 26 730 lignes.

## 7. Contrat FastAPI

[Swagger local](http://127.0.0.1:8000/docs) expose les paramètres, schémas, exemples et erreurs. Les lectures utilisent par défaut le `SIMULATION_RUN_ID` du service. Les dates sont en ISO 8601.

| Méthode et route | Contrat |
| --- | --- |
| `GET /health` | Processus HTTP, indépendant de PostgreSQL |
| `GET /ready` | Connexion, simulation, fenêtre de 29 jours et compatibilité du modèle |
| `GET /api/v1/stores` | Numéro, ville, région, type et cluster |
| `GET /api/v1/families` | Familles de la simulation |
| `GET /api/v1/sales/history` | `store_nbr`, `family`, `start_date` et `end_date` incluses |
| `GET /api/v1/forecasts` | `store_nbr`, `family` et `forecast_origin`, prévisions ordonnées par horizon |
| `POST /api/v1/forecasts/generate` | Corps JSON avec `simulation_id` et `forecast_origin`. 201 si créée, 200 si déjà disponible |
| `GET /api/v1/simulation/status` | Période, dernière clôture, modèle, état et compteurs |

Une ressource inconnue donne 404, une origine incompatible ou une lecture future 409, des paramètres invalides 422 et une dépendance indisponible 503. Les erreurs PostgreSQL et de chargement du modèle sont traduites en messages publics sans paramètres de connexion.

## 8. Tableau de bord

Dans [Streamlit](http://127.0.0.1:8501), les filtres proposent le magasin, la famille, l’origine et 7, 30, 90 jours ou une plage personnalisée. Les ventes cumulées et la moyenne portent sur les jours observés de cette plage. La prévision cumulée et la moyenne ont toujours quinze jours. La variation compare la somme prévue à celle des quinze jours se terminant à l’origine, même si le filtre historique est plus court. Une base nulle ou incomplète rend la comparaison indisponible.

Le graphique distingue les ventes bleues des prévisions vertes, avec un repère d’origine, des infobulles et un zoom. Les jours manquants ne sont pas remplacés par des ventes nulles. Le tableau affiche les quantités arrondies et le téléchargement conserve les valeurs numériques. L’onglet Kafka distingue les clôtures des livraisons. Une pause sans nouveaux événements n’est pas diagnostiquée comme une panne.

## 9. Tests et corrections

Le commit `9a1c89a` a servi à la vérification finale sur une branche propre. Le [XML](pytest_sprint2.xml) contient 62 réussites en 39,60 s, aucun échec, aucune erreur et aucun test ignoré. Les 52 tests hors intégration ont également réussi séparément. Les contrôles Ruff des nouveaux modules et tests passent.

| Groupe | Réussites | Contrôles principaux |
| --- | ---: | --- |
| Sprint 1 | 30 | Pipeline 8, ML 20, PostgreSQL et contraintes 2 |
| API | 11 | Santé, Swagger, disponibilité, catalogue, dates, erreurs, lecture, POST 201 puis 200 dans une transaction annulée |
| Consumer | 9 | JSON et schéma, valeurs invalides, conflits, doublons, messages hors ordre, quarantaine, reprise et ordre des commits |
| Dashboard | 4 | API inaccessible et calcul de variation sans dénominateur valide |
| Service de prévision | 3 | Modèle absent, métadonnées modifiées, relecture, horizons, mutation future, déterminisme et historique insuffisant |
| Producer | 2 | Identité, couverture, ordre chronologique, reprise et cadence |
| Simulation | 2 | Bornes chronologiques et fin de sélection |
| Intégration complète | 1 | Broker et PostgreSQL réels, LightGBM natif, FastAPI sur HTTP et application Streamlit via AppTest |

Les pannes de connexion et de commit sont simulées dans les tests unitaires. La circulation des ventes, la republication, les contraintes SQL et l’inférence ont été exécutées sur les services réels. Le premier passage a révélé une donnée de test incomplète pour la date de fin du Producer. Elle a été corrigée. La première capture Plotly a motivé l’élargissement de la marge de l’axe vertical. Kafka a réessayé une acquisition d’identifiant pendant son démarrage initial, puis confirmé les 1 782 livraisons.

## 10. Démonstration et mesures réelles

Le [rapport automatisé](verification_sprint2.json) identifie la simulation `check-21633396ce72`, son topic isolé et le commit exécuté. La démonstration interactive `demo-01` reproduit les mêmes journées. Le magasin 1 de Quito et la famille GROCERY I servent de série témoin.

| Origine de juillet 2017 | Vente courante | Retard 1 jour | Période prévue | Total prévu sur 15 jours | Lecture du lendemain |
| --- | ---: | ---: | --- | ---: | --- |
| 1er | 2 871 | 2 916 | 2 au 16 juillet | 43 013,12 | HTTP 409 |
| 2 | 1 222 | 2 871 | 3 au 17 juillet | 41 724,55 | HTTP 409 |
| 3 | 2 952 | 1 222 | 4 au 18 juillet | 38 183,38 | HTTP 409 |

1. La première origine couvre 26 730 prédictions. L’écart absolu maximal avec `test_predictions.csv` est de 1,82 × 10⁻¹², sous le seuil de 10⁻⁹.
2. Avec 1 781 ventes du 2 juillet, la date disponible reste le 1er juillet. La dernière clé déclenche la clôture. La republication de toute la journée laisse exactement 1 782 ventes en base.
3. Après le 3 juillet, 5 346 messages ont été reçus, 3 564 ventes insérées, 1 782 doublons ignorés et zéro événement rejeté. Les 15 valeurs et les dates générées à la première origine restent inchangées.
4. Streamlit AppTest vérifie à chaque étape la date sélectionnée, la dernière vente tracée et les quinze valeurs du tableau. Chrome a aussi ouvert le serveur Streamlit réel et téléchargé un CSV de 15 lignes allant du 4 au 18 juillet. Un autre essai dans Chrome a vérifié le zoom et le passage à la famille DAIRY, à l’origine du 1er juillet et à une période de sept jours. Pour GROCERY I au 3 juillet, le tableau de bord indique 82 458 unités observées sur 30 jours et une variation prévue de −7,3 % par rapport aux quinze derniers jours.
5. Un [essai supplémentaire](verification_sprint2_end.json) a rejoué les 14 et 15 août avec une cadence de cinq secondes. L’état est passé à `finished`. Une nouvelle commande de replay a constaté la fin. Les 26 730 prédictions de la dernière origine concordent avec `forecast.csv` au même écart maximal de 1,82 × 10⁻¹². La dernière cible est le 30 août. Aucun réel Kaggle futur n’est disponible pour la noter.

Les quatre captures montrent [Swagger](proofs/01-swagger.png), [Streamlit](proofs/02-dashboard.png), [les journaux du Producer et du Consumer](proofs/03-kafka.png) et [Pytest et les requêtes psql](proofs/04-tests-postgres.png). Les deux dernières sont des captures des sorties réelles regroupées et affichées dans Chrome. Leur contenu a été comparé au texte des sorties avant capture.

## 11. Conformité au cahier des charges

| Exigence | Statut | Preuve |
| --- | --- | --- |
| Préservation du Sprint 1 et exploitation du modèle | Implémentée et vérifiée | 30 tests existants, empreintes et rapprochements aux deux bornes |
| API, Swagger, sélection, historique et prévisions | Implémentée et vérifiée | Huit routes, catalogue 54 × 33, contrôles HTTP |
| Interface française, zoom, séries et export | Implémentée et vérifiée | AppTest, capture du graphique et CSV téléchargé |
| Kafka réel, cadence et reprise par la dernière date complète | Implémentée et vérifiée | CLI, trois partitions, deux intervalles rejoués et test de reprise |
| Consumer transactionnel et idempotent | Implémentée et vérifiée | Rejeu intégral et décompte des clés dans PostgreSQL |
| Isolation temporelle et traitement des jours incomplets | Implémentée et vérifiée | HTTP 409, 1 781 sur 1 782 et tests hors ordre |
| Actualisation des variables sans réentraînement | Implémentée et vérifiée | Valeurs courantes, retards, tests de mutation et version inchangée |
| Conservation des anciennes origines | Implémentée et vérifiée | 80 190 lignes et relecture à l’identique |
| Dépendances locales reproductibles sous Windows | Implémentée et vérifiée | Compose, contrôles de santé, pip et tests en environnement existant |
| Commandes équivalentes sur un hôte Linux | Implémentée mais non vérifiée | Instructions fournies, hôte de validation Windows |
| Documentation, preuves et gestion Git locale | Implémentée et vérifiée | README, diagrammes, quatre captures, XML et JSON |

## 12. Reproduction, limites et suite

Suivre les [commandes exactes du README](../README.md#sprint-2--api-tableau-de-bord-et-replay-kafka) depuis la racine. Pour reproduire l’essai de fin de série dans un terminal PowerShell dédié, avec le Consumer déjà actif, utiliser un identifiant neuf.

```powershell
$env:SIMULATION_RUN_ID = 'end-' + [guid]::NewGuid().ToString('N').Substring(0,10)
$env:SIMULATION_START_DATE = '2017-08-14'
$env:SIMULATION_SECONDS_PER_DAY = '5'
python -m scripts.initialize_simulation
python -m scripts.run_producer --days 2
python -m scripts.run_producer --days 1
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/simulation/status?simulation_id=$env:SIMULATION_RUN_ID"
```

Aucune erreur bloquante connue sur le parcours testé. Les contrôles portent sur deux fenêtres de deux jours, sans essai continu des 45 jours ni panne physique du broker. La configuration mono-broker vise une démonstration locale. L’inférence synchrone retarde la clôture si le modèle est lent. Les simulations et les topics isolés occupent de l’espace tant qu’ils sont conservés. Les CSV, les modèles volumineux, `.env`, les volumes et les journaux locaux sont exclus de Git. Aucun changement n’a été poussé sur GitHub.

Au Sprint 3, l’équipe pourra rapprocher les données archivées par simulation, origine, horizon, cible, magasin, famille et version avec les observations clôturées. Il restera à définir le suivi des erreurs, les règles de correction et de dérive, les conditions de réentraînement, l’orchestration et la sécurité. Le déploiement Cloud et la CI/CD relèvent du Sprint 4.
