# Audit final du Sprint 1 — 17 novembre 2026

## A. Anomalies identifiées

| Gravité | Fichiers | Cause et correction |
| --- | --- | --- |
| Haute | Git, modules ML/SQL/tests/scripts/docs | Sprint 1 non suivi ; origin/main restait au commit 2be6c54. Versionner les composants et publier sans réécriture. |
| Moyenne | features.py | Conversion de tous les nombres en float32 : store_nbr devenait flottant. Identifiants entiers, encodage interne historique conservé. |
| Haute | manifest.json, training.py | Ancien commit et répertoire modifié ; absence de dates. Conserver l'historique et produire une nouvelle expérience après commit du code, avec dates UTC et empreintes. |
| Moyenne | verify_sprint.py | WAPE global seul, registre obligatoire, sélection comparée à tous les runs. Vérifier trois métriques et 15 horizons, candidats du manifeste et registre facultatif. |
| Moyenne | README.md | Sections anciennes, consignes Python contradictoires et résultats non datés. Réorganiser les 14 sections, préciser environnement et validations. |
| Moyenne | scripts/build_sprint_report.py | Affirmations PostgreSQL et compte de tests trompeurs si ignorés. Afficher statut réel, réussites et tests ignorés. |
| Moyenne | .gitignore | Protection limitée à .env ; renforcer variantes, bases et caches, conserver .env.example. |
| Faible | scripts/local_postgres.ps1 | Premier démarrage sans outputs impossible. Créer le dossier parent avant initdb. |

## B. Corrections et portée

Modules fonctionnels conservés. Pas de Sprint 2. Vérificateur étendu aux labels sources, prédictions locales/MLflow, métriques globales et par horizon, empreintes et deuxième entraînement. Deux tests de régression ajoutés. Le PDF du professeur n'est pas présent et n'a pas été modifié ; l'incohérence LevelUP sera explicitée dans le rapport généré.

## C. Validation initiale

Avant correction : 27 réussites, 1 ignoré (PostgreSQL arrêté), pip check sans conflit. XML historique : 28 réussites le 15 novembre, incluant PostgreSQL. Après démarrage du cluster local et premières corrections : 30 réussites. Les preuves finales seront enregistrées après le commit du code.

## D. Publication et provenance

Branche main, distant https://github.com/Mansour10-d/SalesForecastAI.git. Le commit de code précède l'expérience ; le commit suivant publie les preuves qui référencent ce code. Aucun force push ni réécriture de l'historique.

## E. Périmètre pédagogique

Préparation Favorita, baseline, LightGBM global J+1..15, MLflow, PostgreSQL et tests anti-fuite sont implémentés. API, UI, Kafka, Airflow, monitoring, CI et cloud restent hors périmètre.

## F. Réserves

Le manifeste historique git_dirty=true reste une preuve historique et ne peut certifier un commit propre. Une exécution propre nouvelle doit remplacer les preuves principales. Le support Linux/macOS et une installation indépendante sans bibliothèques système restent à vérifier ; GitHub Projects n'est pas accessible par un outil connecté dans cette session.
