# Rapport de fin de Sprint 1 — SalesForecastAI

## Résultat démontré

La chaîne Favorita → features temporelles → baseline → LightGBM → MLflow est évaluée sur les données réelles.
État PostgreSQL de cette vérification : **verified**.
Le WAPE du test passe de 17.7330 % à 16.0012 %, soit 9.77 % de réduction relative.
Ce gain concerne ces fenêtres historiques, pas une garantie de performance future.

## A. Audit initial

Les modules data.py, quality.py et analysis.py ainsi que run_pipeline.py étaient fonctionnels : lecture compacte, contrôles non destructifs, statistiques et graphique descriptif.
Lors de l'audit final, les composants ML, MLflow et PostgreSQL existaient localement mais n'étaient pas suivis par Git.
Le contrôle initial du 17 novembre 2026 a donné 27 réussites et 1 test PostgreSQL ignoré.
Le XML historique du 15 novembre attestait 28 réussites, PostgreSQL inclus : ces deux décomptes concernent des conditions différentes.
Les modules et tests historiques sont conservés. Les empreintes SHA-256 des sept CSV sont vérifiées contre le manifeste de l'entraînement.

## B. Exigences, réalisations et preuves

| Exigence | État | Réalisation et preuve |
| --- | --- | --- |
| Préparation ML | Satisfaite | features.py : clés uniques, jointures validées, absences NaN, pétrole disponible à l'origine uniquement |
| Features sans fuite | Satisfaite | lags calendaires 1/7/14/28, moyennes/écarts-types 7/14/28, tendance, promotions historiques, horizon ; tests de mutation future |
| Séparation chronologique | Satisfaite | splits.py et manifest.json : labels des partitions disjoints |
| Baseline reproductible | Satisfaite | dernier même jour de semaine connu à l'origine, repli moyenne 7 jours puis zéro si aucun historique |
| Modèle global | Satisfaite | 54 magasins × 33 familles, un LightGBM direct pour 15 horizons, sauvegarde native et rechargement identique |
| Évaluation | Satisfaite | WAPE/MAE/RMSE globaux et 15 horizons ; validation distincte du test ; recalcul indépendant des exports |
| MLflow | Satisfaite | deux candidats tracés, sélection par validation, artefacts relus ; registre vérifié si demandé lors de l'entraînement |
| PostgreSQL | verified | six tables ; les comptes et l'aller-retour vérifiés figurent en section F |
| Tests | Satisfaite | 30 réussites sur 30 tests collectés, 0 échecs, 0 erreurs, 0 ignorés |
| Documentation et rapport | Satisfaite | README, rapport généré, métriques et preuves compactes versionnables dans docs/ |
| Kanban GitHub Projects | Non vérifié | aucun connecteur GitHub authentifié disponible ; aucun statut modifié |

## C. Protocole temporel et disponibilité

L'origine t est la clôture du jour : ventes et promotions du jour supposées disponibles à cet instant.
sales_current vaut y(t), lag_k vaut y(t-k) ; les fenêtres mobiles incluent t et ignorent les absences, dont le nombre est exposé par count_k.
Une absence de vente n'est jamais imputée à zéro dans l'historique ou les labels. Les labels manquants sont exclus de l'évaluation.
Le repli zéro appartient uniquement à la baseline lorsqu'aucune observation historique utilisable n'existe.
Le modèle reçoit les NaN nativement. Le pétrole est la dernière observation non nulle à t ou avant, sans backfill.
Les événements sont agrégés à l'origine après exclusion des événements transférés et filtrage National/Regional/Local ; les lignes de type Transfer non transférées sont conservées à leur date effective.
Les événements futurs ne sont pas exploités, faute de preuve de disponibilité de leur calendrier historique. Seul le calendrier déterministe des cibles est utilisé.
Aucune transaction ni promotion future n'est utilisée. test.csv Kaggle n'entre ni dans les features ni dans les métriques.

| Partition | Origines | Labels | Lignes |
| --- | --- | --- | --- |
| train | 2016-01-01 → 2017-04-07 (34 origines) | 2016-01-02 → 2017-04-22 | 907038 |
| validation | 2017-05-01 → 2017-06-16 (4 origines) | 2017-05-02 → 2017-07-01 | 106920 |
| test | 2017-07-01 → 2017-07-31 (3 origines) | 2017-07-02 → 2017-08-15 | 80190 |

Les origines d'apprentissage sont espacées de 14 jours : 907038 exemples plutôt qu'une expansion de tout l'historique × 15.
L'apprentissage utilise 2016–avril 2017 pour couvrir un cycle annuel récent ; les données antérieures restent accessibles comme historique, mais ne servent pas toutes de labels.
La validation comprend quatre blocs de 15 jours (le 1er juin n'est pas une cible), et le test trois blocs consécutifs couvrant 45 jours.
Les observations déjà disponibles à chaque nouvelle origine de test peuvent alimenter ses features : évaluation à origines glissantes, sans réentraînement.
Les horizons au sein d'une origine ne réutilisent aucune vente future. Les labels d'apprentissage peuvent se chevaucher entre origines d'apprentissage, jamais entre partitions.

## D. Résultats réels

| partition | model | rows | wape | mae | rmse |
| --- | --- | --- | --- | --- | --- |
| validation | baseline | 106920 | 19.6562 | 95.0983 | 383.3442 |
| validation | lightgbm | 106920 | 15.2292 | 73.6798 | 293.3415 |
| test | baseline | 80190 | 17.7330 | 84.5567 | 330.0295 |
| test | lightgbm | 80190 | 16.0012 | 76.2992 | 272.7733 |

WAPE = 100 × somme des erreurs absolues / somme des ventes absolues. Il ne s'agit pas d'une moyenne des WAPE par série.
Si le dénominateur est nul : 0 si toutes les erreurs sont nulles, sinon +infini. Les vecteurs vides ou non finis sont rejetés.

### WAPE par horizon sur le test

| horizon | baseline | lightgbm | gain_points |
| --- | --- | --- | --- |
| 1 | 20.7546 | 13.7997 | 6.9548 |
| 2 | 21.1677 | 13.7663 | 7.4015 |
| 3 | 17.3210 | 17.8517 | -0.5307 |
| 4 | 16.5636 | 15.7053 | 0.8583 |
| 5 | 15.2184 | 15.7578 | -0.5394 |
| 6 | 13.4426 | 15.0486 | -1.6060 |
| 7 | 18.8717 | 13.5079 | 5.3638 |
| 8 | 13.9768 | 14.3110 | -0.3342 |
| 9 | 14.6029 | 14.5418 | 0.0611 |
| 10 | 15.2294 | 17.1708 | -1.9414 |
| 11 | 16.9538 | 17.6828 | -0.7290 |
| 12 | 23.5501 | 23.1207 | 0.4294 |
| 13 | 20.9195 | 19.9781 | 0.9414 |
| 14 | 20.8982 | 14.8217 | 6.0765 |
| 15 | 15.4058 | 15.1147 | 0.2910 |

Un gain positif favorise LightGBM. Baseline meilleure aux horizons : J+3, J+5, J+6, J+8, J+10, J+11.
Le choix sur WAPE global de validation ne garantit pas une domination par horizon sur le test.
La saisonnalité hebdomadaire peut avantager la baseline ; cette explication reste une hypothèse, sans ablation permettant de l'établir.

![Prévisions et WAPE du test](test_comparison.png)

### Sélection et reproductibilité

| run_id | leaves | wape | mae | rmse |
| --- | --- | --- | --- | --- |
| 73be91516bf14bfb9cf34cee605ba383 | 31 | 16.0680 | 77.7379 | 307.4394 |
| 9f8be5ab820c4af7821e3b3996b1be7b | 63 | 15.2292 | 73.6798 | 293.3415 |

Modèle retenu : `9f8be5ab820c4af7821e3b3996b1be7b`. Les deux candidats ont 180 arbres, learning_rate=0.05, graine 42, objectif regression_l1 et quatre threads.
Le nombre de feuilles (31 ou 63) est sélectionné uniquement par WAPE de validation. Le test est évalué ensuite, sans nouveau réglage ni réentraînement.
L'objectif L1 minimise la somme des erreurs absolues, cohérente avec WAPE sur une population fixe. Les prévisions exposées sont bornées à zéro.
Python 3.14.5, dépendances et fenêtres exactes dans [manifest.json](manifest.json).
Pour cet audit : SQLite MLflow dans outputs/final_sprint1/mlflow.db ; artefacts dans outputs/final_sprint1/mlartifacts. Les commandes sans option utilisent outputs/sprint1.
Version enregistrée correspondant au run : 1 (None si registre non demandé) ; cela prépare une référence manuelle, sans champion/challenger automatisé.

## E. Exemple réel d'inférence

Magasin 1, GROCERY I, modèle rechargé, origine 15/08/2017 :

| origin | target_date | horizon | prediction |
| --- | --- | --- | --- |
| 2017-08-15 | 2017-08-16 | 1 | 2462.2260 |
| 2017-08-15 | 2017-08-17 | 2 | 2155.6540 |
| 2017-08-15 | 2017-08-18 | 3 | 2482.3369 |
| 2017-08-15 | 2017-08-19 | 4 | 2493.9119 |
| 2017-08-15 | 2017-08-20 | 5 | 1915.2898 |
| 2017-08-15 | 2017-08-21 | 6 | 2448.8213 |
| 2017-08-15 | 2017-08-22 | 7 | 2377.4505 |
| 2017-08-15 | 2017-08-23 | 8 | 2437.5130 |
| 2017-08-15 | 2017-08-24 | 9 | 2103.5798 |
| 2017-08-15 | 2017-08-25 | 10 | 2391.4988 |
| 2017-08-15 | 2017-08-26 | 11 | 2426.0127 |
| 2017-08-15 | 2017-08-27 | 12 | 1940.9076 |
| 2017-08-15 | 2017-08-28 | 13 | 2375.8437 |
| 2017-08-15 | 2017-08-29 | 14 | 2328.8425 |
| 2017-08-15 | 2017-08-30 | 15 | 2417.0152 |

Ces prévisions ne peuvent pas être évaluées avec test.csv Kaggle, qui ne contient pas les ventes observées.
Le fichier complet contient 26730 lignes, soit 54 × 33 × 15 (jusqu'au 30 août, pas les 16 jours de la soumission Kaggle).

## F. PostgreSQL et tests

Tables : stores, families, sales, model_versions, forecast_runs, forecasts.
Le couple origine/version identifie une exécution rejouable ; chaque prévision référence son magasin, sa famille et cette exécution.
La date cible est contrainte à origine + horizon ; horizon entre 1 et 15 ; quantités finies non négatives ; clés primaires et étrangères en SQL.
COPY vers une table temporaire puis UPSERT synchronise les ventes. Un verrou transactionnel sérialise l'initialisation du schéma.
Les tests d'intégration sont transactionnels avec rollback. Aucun mot de passe n'est conservé dans le code ; DATABASE_URL configure la connexion.
La base de démonstration est isolée, locale sur 127.0.0.1:55432, avec authentification trust ; destinée uniquement aux essais locaux.

Comptes constatés : `{"stores": 54, "families": 33, "sales": 3000888, "model_versions": 2, "forecast_runs": 2, "forecasts": 53460}`.
Preuves : [verification.json](verification.json), [pytest.xml](pytest.xml). L'égalité des prédictions avant/après rechargement natif et depuis MLflow a été vérifiée.
Le pipeline historique complet et pip check ont également été exécutés avec succès. La base conserve le run historique et celui de cet audit : 53 460 prévisions au total, dont 26 730 pour le run évalué ; il ne s’agit pas de doublons.
Les empreintes des deux modèles entraînés et des deux exports de prédictions sont identiques ; voir [repeat_manifest.json](repeat_manifest.json).

## Traçabilité

Commit évalué : `635c3f54c1958bfb04817782049d6e0e3dfbe5d8` ; répertoire modifié au lancement : `False`.
Début UTC : 2026-11-17T09:46:12.730701+00:00 ; fin UTC : 2026-11-17T09:48:20.681367+00:00.
Le manifeste référence le commit de code antérieur au commit de publication des preuves : aucune autoréférence.
Les empreintes du code, des données, du modèle et des exports sont conservées dans le manifeste.
Deuxième entraînement identique : True.
Les artefacts historiques étaient associés à un répertoire modifié ; leur ancien hash ne décrivait pas seul le code exécuté.

## Incohérence du cahier des charges

L'intitulé « LevelUP » dans « Existing Baseline Summary », signalé par le porteur du projet, décrit un autre projet.
Le PDF original n'est pas présent dans ce dépôt et n'a pas été modifié. Paragraphe de remplacement proposé :

> SalesForecastAI dispose d'une chaîne Python de préparation et de contrôle des CSV Corporación Favorita, d'une analyse descriptive, d'une baseline saisonnière et d'un modèle global LightGBM direct J+1 à J+15. Le Sprint 1 comprend une validation temporelle, le suivi MLflow, la persistance PostgreSQL et des tests Pytest. API, interface utilisateur, streaming et orchestration sont prévus dans les sprints suivants.

L’installation indépendante depuis requirements.txt, sans bibliothèques système, a également passé 30 tests et la relecture des artefacts MLflow. Voir [clean_pytest.xml](clean_pytest.xml) et [clean_environment_verification.json](clean_environment_verification.json).

## Difficultés rencontrées

L'audit a dû réconcilier des fichiers locaux non suivis avec une ancienne version GitHub, préserver l'encodage catégoriel des modèles tout en rétablissant des identifiants entiers, et distinguer résultats historiques et nouvelles preuves. Le registre MLflow optionnel était auparavant imposé par le vérificateur. Ces points ont été corrigés ; les métriques n'ont pas changé. La publication GitHub reste bloquée par l'authentification indisponible. Voir [l'audit final](FINAL_AUDIT.md).

## G. Limites et préparation du Sprint 2

- Test de 45 jours seulement, sans couverture annuelle ni intervalle d'incertitude. Les fortes ventes dominent le WAPE ; les quantités des familles sont hétérogènes.
- Deux configurations seulement : aucune prétention à un optimum d'hyperparamètres. L'espacement des origines réduit la mémoire et la diversité des exemples.
- Les données du jour doivent être disponibles à la clôture. En production, retards de remontée et corrections historiques nécessiteront des horodatages de disponibilité.
- Pas de promotions planifiées, transactions ni événements futurs. L'utilité marginale du pétrole et des événements historiques n'a pas fait l'objet d'une ablation.
- Les nouvelles catégories sont traitées comme inconnues par LightGBM ; aucun score de qualité cold-start n'est revendiqué.
- Le modèle sélectionné reste entraîné sur la partition d'apprentissage ; une politique explicite de réentraînement devra être définie plus tard.
- Pour Sprint 2 : conserver le contrat d'inférence, le modèle référencé et DATABASE_URL ; configurer un compte PostgreSQL authentifié pour un service partagé.
- FastAPI, Streamlit, Kafka, Airflow, monitoring, réentraînement automatique, authentification API et cloud restent hors périmètre et non développés.

Les commandes reproductibles sont détaillées dans [README.md](../README.md). Ce rapport est généré par scripts/build_sprint_report.py à partir des artefacts exécutés, puis complété par les constats de l’audit final, sans valeurs expérimentales inventées.
