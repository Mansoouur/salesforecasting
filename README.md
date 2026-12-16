# SalesForecastAI — Présentation du projet

SalesForecastAI prévoit les quantités vendues par magasin et famille de produits de Corporación Favorita, de **J+1 à J+15**. Le Sprint 1 fournit une chaîne Python expérimentale : préparation, baseline, LightGBM, MLflow, PostgreSQL et tests temporels.

Le [rapport du Sprint 1](docs/SPRINT1_REPORT.md) présente les mesures, leur provenance et les limites. Le [rapport d’audit final](docs/FINAL_AUDIT.md) décrit les corrections et validations.

Le [Sprint 2](#sprint-2--api-tableau-de-bord-et-replay-kafka) ajoute le replay de ventes réelles, le service de prévision et le tableau de bord interactif.

## Contexte et problématique métier

Anticiper les quantités peut aider à planifier les stocks. Les ventes observées ne mesurent cependant ni la demande perdue en rupture ni le chiffre d’affaires. Les unités des familles sont hétérogènes ; un gain de WAPE ne prouve pas un gain de rentabilité.

## Objectifs du Sprint 1

- Préparer Favorita sans modifier les CSV originaux.
- Construire des variables disponibles à la clôture de chaque origine et séparer chronologiquement les labels.
- Comparer une baseline saisonnière à un LightGBM global multi-horizon.
- Tracer les expériences et sauvegarder/recharger les modèles avec MLflow.
- Stocker et relire les ventes et prévisions dans PostgreSQL ; valider le code avec Pytest.

## Dataset Corporación Favorita

Télécharger les sept CSV depuis la [compétition Kaggle](https://www.kaggle.com/competitions/store-sales-time-series-forecasting/data), selon ses conditions d’accès, et les extraire dans `store-sales-time-series-forecasting/` :

| CSV | Rôle |
| --- | --- |
| `train.csv` | 3 000 888 ventes historiques, 54 magasins × 33 familles, 2013–15/08/2017 |
| `stores.csv` | Ville, État, type et cluster des 54 magasins |
| `oil.csv` | Prix du pétrole, avec valeurs manquantes |
| `holidays_events.csv` | Événements et portée géographique |
| `transactions.csv` | Transactions par magasin/jour, conservées pour les diagnostics |
| `test.csv` | Dates futures Kaggle, sans ventes observées |
| `sample_submission.csv` | Format de soumission, sans vérité terrain |

Les CSV sont exclus de Git. `sales` est une quantité parfois fractionnaire ; `onpromotion` est un nombre d’articles, pas un booléen. Les quatre 25 décembre absents restent manquants. Les zéros observés sont conservés. Les transactions ne sont pas utilisées par le modèle.

## Architecture du projet

```text
CSV Favorita → data / quality / analysis → diagnostics
             → features + splits → baseline / LightGBM
                                  → evaluation → exports et rapport
                                  → MLflow → modèles et provenance
                                  → PostgreSQL → ventes et prévisions
```

| Fichiers | Responsabilité |
| --- | --- |
| `salesforecast/data.py`, `quality.py`, `analysis.py` | Lecture, transformations non destructives et analyse |
| `salesforecast/features.py`, `splits.py` | Variables à l’origine et séparation temporelle |
| `salesforecast/model.py`, `training.py` | Apprentissage, sélection, sérialisation et inférence |
| `salesforecast/evaluation.py`, `tracking.py` | Métriques, graphique et MLflow |
| `salesforecast/database.py`, `sql/001_initial.sql` | Schéma et persistance transactionnelle |
| `run_pipeline.py`, `run_ml.py`, `verify_sprint.py` | Commandes et vérification des artefacts |
| `tests/`, `scripts/`, `docs/` | Tests, génération du rapport, preuves compactes |

## Pipeline Data Science / Machine Learning

Le pipeline descriptif contrôle les schémas, doublons, valeurs, références et dates. L’entraînement construit les features pour les origines définies dans `splits.py`, compare deux candidats sur validation, puis mesure le modèle sélectionné sur test. Il ne réentraîne pas sur validation/test.

| Partition | Origines (paramètres par défaut) | Labels | Exemples |
| --- | --- | --- | ---: |
| Apprentissage | 01/01/2016–07/04/2017, pas 14 jours | 02/01/2016–22/04/2017 | 907 038 |
| Validation | 01/05, 16/05, 01/06, 16/06/2017 | 02/05–01/07, hors 01/06 | 106 920 |
| Test | 01/07, 16/07, 31/07/2017 | 02/07–15/08/2017 | 80 190 |

Les labels ne se chevauchent pas entre partitions. Le test est une évaluation à origines glissantes : les ventes devenues disponibles à une nouvelle origine alimentent ses features, sans réentraînement. Le fichier Kaggle `test.csv` n’entre pas dans les métriques.

## Feature Engineering et protection temporelle

L’origine `t` est la clôture de la journée : `sales_current=y(t)`, lags calendaires 1/7/14/28, moyennes/écarts-types/comptages 7/14/28 incluant `t`, tendance, promotions historiques et calendrier déterministe de la cible. Le pétrole est la dernière valeur connue à `t`, sans remplissage depuis le futur. Les événements sont utilisés à l’origine uniquement, filtrés par portée et transfert.

Magasin, famille, ville, État, type et cluster sont catégoriels pour LightGBM ; le vocabulaire est figé à l’apprentissage. Une catégorie inconnue devient manquante. `store_nbr` et `horizon` restent entiers dans les exports, dates en ISO, familles textuelles, ventes et prédictions numériques. L’encodage interne des catégories numériques conserve la représentation historique pour recharger les modèles existants. Les features et labels ML utilisent la précision float32 historique ; les calculs de métriques utilisent float64.

Les absences restent NaN ; seuls les labels manquants sont exclus. Les tests modifient les ventes/promotions/pétrole futurs pour vérifier que les features restent identiques. L’absence de fuite suppose que les observations du jour sont disponibles à la clôture ; le dataset ne contient pas d’horodatage de publication permettant de vérifier cette hypothèse opérationnelle.

## Baseline et modèle LightGBM

La baseline répète le dernier même jour de semaine connu à l’origine ; J+8/J+15 remontent de 14/21 jours depuis la cible. Repli : moyenne sur sept jours, puis zéro uniquement si aucun historique utilisable.

Un seul LightGBM global direct utilise l’horizon comme variable. Deux candidats : 31 et 63 feuilles, 180 arbres, learning rate 0,05, objectif L1, graine 42, quatre threads et mode déterministe. Le WAPE de validation sélectionne le modèle. Les prédictions sont finies et bornées à zéro.

## Résultats expérimentaux

Mesures reproduites le 17/11/2026 depuis le commit `635c3f5`, paramètres par défaut ; les valeurs et identifiants exacts de l’exécution publiée figurent dans le [manifeste](docs/manifest.json) et le [rapport](docs/SPRINT1_REPORT.md).

| Partition / modèle | WAPE (%) | MAE | RMSE |
| --- | ---: | ---: | ---: |
| Validation / baseline | 19,6562 | 95,0983 | 383,3442 |
| Validation / LightGBM | 15,2292 | 73,6798 | 293,3415 |
| Test / baseline | 17,7330 | 84,5567 | 330,0295 |
| Test / LightGBM | 16,0012 | 76,2992 | 272,7733 |

WAPE = 100 × somme des erreurs absolues / somme des ventes absolues ; MAE et RMSE sont en quantités. Le WAPE global n’est pas une moyenne des WAPE par horizon. Dénominateur nul : zéro si prévisions parfaites, sinon infini.

La baseline reste meilleure à **J+3, J+5, J+6, J+8, J+10 et J+11**. La sélection globale ne garantit pas une domination à chaque horizon. Le gain global historique relatif de 9,77 % concerne ces 45 jours uniquement.

![Comparaison réelle et WAPE par horizon](docs/test_comparison.png)

## MLflow et PostgreSQL

MLflow conserve hyperparamètres, métriques globales et par horizon, versions, empreintes des sources, fichiers de code et modèles. Par défaut : `outputs/sprint1/mlflow.db` et `outputs/sprint1/mlartifacts/`. `--register` ajoute le registre `SalesForecastAI` et l’alias manuel `reference`. `best-run` recherche le meilleur WAPE de validation de l’expérience : comparer uniquement des protocoles identiques. Le manifeste identifie toujours le candidat choisi dans son propre entraînement.

PostgreSQL contient `stores`, `families`, `sales`, `model_versions`, `forecast_runs`, `forecasts`. Clés primaires/étrangères, unicité origine/version, horizon 1..15, cible=origine+horizon et valeurs finies non négatives sont contraintes. COPY/UPSERT et transactions permettent de rejouer les insertions.

La connexion vient de `DATABASE_URL`. `.env.example` documente les variables sans secret ; les CLI historiques du Sprint 1 ne chargent pas automatiquement un fichier `.env`. Modèles, bases et exports volumineux sont exclus de Git et régénérés par les commandes ci-dessous.

## Tests et validation

```powershell
.\.venv\Scripts\python.exe -m pytest -q --junitxml=outputs/pytest.xml
```

Sans `DATABASE_URL`, le test PostgreSQL est **ignoré**, pas réussi. `-m 'not integration'` le désélectionne. Les huit tests historiques lisent des extraits Kaggle : télécharger les données avant la suite complète. Les tests ML utilisent des fixtures contrôlées.

L’audit initial du 17/11/2026 a donné 27 réussites et 1 ignoré. Le XML du 15/11/2026 contenait 28 réussites avec PostgreSQL. Deux tests de régression supplémentaires portent sur les types/métriques et le déterminisme. **Validation finale : 30 réussites, 0 échec, 0 ignoré, PostgreSQL inclus.** Deux entraînements indépendants donnent des modèles et prédictions identiques. Consulter [pytest.xml](docs/pytest.xml) et [verification.json](docs/verification.json) pour les résultats finaux datés.

`verify_sprint.py` recalcule WAPE/MAE/RMSE globaux et J+1..J+15, rapproche labels et baseline des sources, recharge les modèles natif et MLflow, contrôle leurs prédictions et fait un aller-retour PostgreSQL si configuré. Le registre est vérifié seulement lorsqu’il a été demandé.

## Installation et exécution

Environnement validé : **Python 3.14.5**, versions directes fixées dans [requirements.txt](requirements.txt). Utiliser Python 3.14 pour reproduire cet environnement ; les autres versions et plateformes ne sont pas certifiées par cet audit. Une installation vierge sans bibliothèques système a également passé les 30 tests et la vérification des artefacts. Les dépendances transitives restent résolues par pip ; [environment-freeze-windows.txt](docs/environment-freeze-windows.txt) conserve la résolution complète validée sous Windows/Python 3.14 (dont des packages spécifiques à Windows).

Depuis la racine du dépôt, sous Windows/PowerShell :

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe run_pipeline.py all
.\.venv\Scripts\python.exe run_ml.py train --stride 14 --rounds 180 --register
.\.venv\Scripts\python.exe run_ml.py predict --origin 2017-08-15
.\.venv\Scripts\python.exe run_ml.py best-run
.\.venv\Scripts\python.exe verify_sprint.py
.\.venv\Scripts\python.exe scripts/build_sprint_report.py
.\.venv\Scripts\mlflow.exe ui --backend-store-uri sqlite:///outputs/sprint1/mlflow.db --host 127.0.0.1 --port 5000
```

Lancer Pytest avant de générer le rapport. Consulter [MLflow local](http://127.0.0.1:5000). Les chemins de données et de sortie sont personnalisables avec `--data-dir` et `--output-dir` ; `predict` accepte aussi `--model-dir`. Les artefacts MLflow locaux contiennent des chemins absolus : les régénérer après un déplacement du projet.

PostgreSQL 18 installé, cluster local de démonstration :

```powershell
.\scripts\local_postgres.ps1 start
$env:DATABASE_URL='postgresql://salesforecast_test@127.0.0.1:55432/postgres'
.\.venv\Scripts\python.exe run_ml.py db-init
.\.venv\Scripts\python.exe run_ml.py db-sync
.\.venv\Scripts\python.exe run_ml.py db-save
# Remplacer UUID_RETOURNE par la sortie de db-save
.\.venv\Scripts\python.exe run_ml.py db-query --run-id UUID_RETOURNE
.\.venv\Scripts\python.exe -m pytest -q --junitxml=outputs/pytest.xml
.\.venv\Scripts\python.exe verify_sprint.py
.\scripts\local_postgres.ps1 stop
```

Le script accepte `-PgBin` pour un autre dossier d’installation. Le cluster `outputs/postgres-test/` utilise `trust` sur 127.0.0.1 uniquement ; réserver ce mode à la démonstration locale. Pour une base partagée, utiliser un compte authentifié et définir `DATABASE_URL` dans l’environnement.

Linux/macOS (commandes équivalentes, non exécutées dans cet audit Windows) :

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
python run_pipeline.py all
python run_ml.py train --register
python -m pytest -q --junitxml=outputs/pytest.xml
# Pour une base déjà créée et autorisée :
export DATABASE_URL='postgresql://USER:PASSWORD@localhost:5432/salesforecast'
python run_ml.py db-init
python run_ml.py db-sync
python run_ml.py db-save
python verify_sprint.py
python scripts/build_sprint_report.py
mlflow ui --backend-store-uri sqlite:///outputs/sprint1/mlflow.db --host 127.0.0.1 --port 5000
```

Selon la plateforme, LightGBM peut nécessiter un runtime OpenMP. Les données, modèles et bases locales ne sont pas nécessaires à la lecture du dépôt, mais le sont aux vérifications correspondantes.

Pour vérifier un second entraînement sans écraser le premier :

```powershell
.\.venv\Scripts\python.exe run_ml.py train --output-dir outputs/repeat --stride 14 --rounds 180
.\.venv\Scripts\python.exe verify_sprint.py --repeat-dir outputs/repeat
```

**Chronologie des preuves :** commiter le code, exécuter depuis un état propre, puis publier les preuves dans un commit distinct. `git_revision` désigne le code évalué ; `git_dirty` reflète l’état réel au lancement. Le manifeste inclut dates UTC, dépendances, paramètres, fenêtres et empreintes. Il ne prétend pas contenir le hash du commit qui l’ajoute lui-même. Pour un état modifié, les empreintes du code complètent le hash Git sans transformer artificiellement `git_dirty` en faux.

## Sprint 2 — API, tableau de bord et replay Kafka

Le parcours local relie `train.csv`, un Producer Python, Kafka en mode KRaft, un Consumer transactionnel, PostgreSQL, le modèle du Sprint 1, FastAPI et Streamlit. Le [rapport](docs/SPRINT2_REPORT.md) donne les résultats, les [diagrammes](docs/SPRINT2_ARCHITECTURE.md) expliquent la clôture et le [compte rendu de Session 7](docs/SESSION7.md) résume les travaux.

**Pourquoi le 2 juillet 2017 ?** La dernière cible de validation du modèle est le 1er juillet inclus. On initialise donc l’historique au soir du 1er juillet. Les premières prévisions couvrent le 2 au 16 juillet. Le replay parcourt les observations de `train.csv` du 2 juillet au 15 août. Le fichier Kaggle `test.csv` ne contient aucune vente observée.

### Préparer le poste

Utiliser Python 3.14, Git, Docker Compose v2 avec conteneurs Linux et les CSV décrits en début de README. Exécuter les commandes à la racine du dépôt. Les ports par défaut sont 55433 pour PostgreSQL, 19092 pour Kafka, 8000 pour FastAPI et 8501 pour Streamlit. Prévoir de l’espace pour la référence, les index et les prévisions de chaque simulation.

Sous PowerShell, sur un nouveau clone, créer un environnement et une configuration locale. Réutiliser le venv et le fichier `.env` s’ils existent déjà.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
if (-not (Test-Path .env)) {
    (Get-Content -Raw .env.example).Replace('CHANGE_ME', [guid]::NewGuid().ToString('N')) | Set-Content -Encoding ascii .env
}
```

Sous Linux, utiliser ces équivalents puis activer le venv dans chaque terminal.

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
if [ ! -f .env ]; then
  umask 077
  sed "s/CHANGE_ME/$(python -c 'import secrets; print(secrets.token_hex(16))')/" .env.example > .env
fi
```

Pour les commandes communes ci-dessous, `python` désigne l’interpréteur du venv. Sous PowerShell, exécuter `.\.venv\Scripts\Activate.ps1` dans chaque terminal ou remplacer `python` par `.\.venv\Scripts\python.exe`. Les variables du terminal priment sur `.env`. En particulier, éviter de conserver un `DATABASE_URL` du Sprint 1 dans la session du Sprint 2.

**Artefacts requis.** Le modèle natif et les données volumineuses restent hors Git. Utiliser le répertoire `outputs/final_sprint1/model` contenant `model.txt` et `metadata.json` avec `manifest.json` dans le dossier parent. Conserver aussi `test_predictions.csv` dans ce parent pour le contrôle de parité. Pour un entraînement Sprint 1 déjà disponible ailleurs, adapter `MODEL_PATH` dans `.env`. Sur un clone dépourvu d’artefact, la commande **manuelle du Sprint 1** suivante régénère l’ensemble dans un dossier neuf. Elle crée un nouvel identifiant MLflow. Ne pas l’exécuter si l’artefact existe déjà.

```bash
python run_ml.py train --output-dir outputs/final_sprint1 --stride 14 --rounds 180 --register
```

### Initialiser les services locaux

```bash
docker compose -f docker-compose.sprint2.yml up -d --wait
docker compose -f docker-compose.sprint2.yml ps
python -m scripts.initialize_simulation
```

L’initialisation applique les deux migrations et charge la référence uniquement si elle est vide. Le premier import peut durer plusieurs minutes. Une référence préexistante doit provenir du même jeu Favorita complet. L’outil conserve les ventes existantes et refuse une cardinalité différente. Avec le même identifiant, il conserve aussi la progression et les prévisions déjà générées.

Ouvrir trois terminaux pour les processus persistants.

| Terminal | Commande |
| --- | --- |
| Consumer | `python -m scripts.run_consumer` |
| FastAPI | `python -m uvicorn salesforecast.api.main:app --host 127.0.0.1 --port 8000` |
| Streamlit | `python -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.headless true --server.port 8501` |

Ouvrir [Swagger](http://127.0.0.1:8000/docs), [la disponibilité](http://127.0.0.1:8000/ready), [la progression](http://127.0.0.1:8000/api/v1/simulation/status) et [le tableau de bord](http://127.0.0.1:8501). Le tableau de bord lit uniquement l’API. Sélectionner le magasin 1 de Quito, `GROCERY I` et la dernière origine. Les quantités peuvent être fractionnaires.

### Démonstration manuelle

Depuis un quatrième terminal et une simulation neuve, exécuter une commande à la fois. Après chaque envoi, vérifier les compteurs dans **Simulation Kafka** avec **Actualiser**. La republication attend les accusés du broker. Laisser le Consumer valider le lot avant de lire les compteurs.

```bash
python -m scripts.run_producer --days 1
python -m scripts.run_producer --repeat 2017-07-02
python -m scripts.run_producer --days 1
```

Le 2 juillet apporte 1 782 ventes. Sa republication laisse ce nombre inchangé. Le 3 juillet porte le total à 3 564 ventes et les prévisions à 80 190 lignes sur trois origines. Revenir à l’origine du 1er juillet pour consulter les prévisions initiales. Le bouton **Exporter en CSV** télécharge les 15 lignes de la série choisie.

Pour poursuivre depuis la dernière clôture jusqu’à la fin configurée, lancer `python -m scripts.run_producer`. Pour repartir du début, choisir un nouveau `SIMULATION_RUN_ID` dans `.env`, relancer l’initialisation puis redémarrer les services Python. `SIMULATION_START_DATE` et `SIMULATION_END_DATE` sont inclusives, dans la fenêtre réservée. `SIMULATION_SECONDS_PER_DAY` règle l’espacement minimal entre deux débuts de journée dans une même commande, à 10 secondes par défaut. Le Producer attend aussi la clôture. Le topic `sales.events` et le groupe sont configurables dans `.env`.

### Tests et contrôle indépendant

Avec PostgreSQL, Kafka et FastAPI actifs, le vérificateur crée sa propre simulation et ses propres topic et groupe. Il exécute le Consumer et Streamlit AppTest dans le processus de test, avec des requêtes HTTP vers FastAPI. Les tests et le vérificateur conservent les simulations isolées pour inspection.

```powershell
$env:SPRINT2_E2E='1'
python -m pytest -q -rs --junitxml=outputs/sprint2.xml
python -m scripts.verify_sprint2 --output outputs/verification_sprint2.json
```

```bash
SPRINT2_E2E=1 python -m pytest -q -rs --junitxml=outputs/sprint2.xml
python -m scripts.verify_sprint2 --output outputs/verification_sprint2.json
```

Le contrôle sur deux jours exige au moins deux dates configurées. Sans `SPRINT2_E2E=1`, le test de bout en bout est ignoré. `python -m pytest -q -m "not integration"` exclut les services externes. Les tests historiques restent dépendants des CSV. Les preuves publiées sont [le XML Pytest](docs/pytest_sprint2.xml) et [le rapport JSON](docs/verification_sprint2.json).

### Dépannage et limites

| Symptôme | Vérification et action |
| --- | --- |
| Port déjà pris | Modifier `POSTGRES_PORT` ou `KAFKA_PORT` dans `.env` puis relancer Compose. Adapter `API_BASE_URL` si le port HTTP change. |
| Erreur 503 | Contrôler `docker compose -f docker-compose.sprint2.yml ps`, `DATABASE_URL`, le manifeste, le modèle, les trois CSV annexes et l’initialisation. Le mot de passe du volume PostgreSQL existant reste celui du premier démarrage. |
| Aucune progression | Vérifier topic, groupe, Consumer et `replay.progress`. Une pause du Producer est normale. Après correction, relancer le Producer. |
| Rejet ou conflit | Rechercher le motif et le contenu brut dans `replay.rejections`. Une correction métier demande une décision humaine. |
| Erreur 409 | Utiliser une origine clôturée et une fin d’historique au plus égale à `available_date`. |
| Swagger vide | Le navigateur doit pouvoir charger les ressources Swagger par défaut de FastAPI. Le contrat reste sur `/openapi.json`. |

Pour arrêter, utiliser Ctrl+C dans les terminaux puis `docker compose -f docker-compose.sprint2.yml stop`. Les volumes sont persistants. Cette configuration utilise un seul broker local sans haute disponibilité. L’inférence est synchrone à la clôture. Une panne entre les deux validations peut provoquer une nouvelle livraison. Les contraintes SQL protègent les ventes. Le contrôle d’accès avancé, le monitoring, le réentraînement et le déploiement public restent hors du Sprint 2.

## Organisation des sprints

| Sprint | Périmètre | État |
| --- | --- | --- |
| 1 | Favorita, protection temporelle, baseline, LightGBM, MLflow, PostgreSQL, Pytest | Implémenté ; preuves et limites dans le rapport |
| 2 | FastAPI, Streamlit, Kafka | Implémenté et vérifié en local, voir [le rapport](docs/SPRINT2_REPORT.md) |
| 3 | Airflow, monitoring, réentraînement, sécurité | Non développé |
| 4 | Industrialisation, GitHub Actions, Cloud | Non développé |

L’incohérence « LevelUP » du cahier des charges est signalée, avec un paragraphe de remplacement, dans le rapport. Le PDF du professeur n’a pas été modifié. GitHub Projects n’est pas validé par les preuves de code : aucun statut n’est changé sans accès vérifiable.

## Limites et perspectives

Évaluation limitée à 45 jours de test, deux configurations et des données historiques ; pas d’intervalles, d’ablation ni de mesure de démarrage sans historique. Les volumes importants dominent le WAPE. L’inférence produit 26 730 lignes jusqu’au 30 août 2017 : J+16, nécessaire au dernier jour Kaggle, est hors du contrat. Les observations doivent être disponibles à la clôture. Le Sprint 1 est une base expérimentale reproductible, pas un service exploité en production.
