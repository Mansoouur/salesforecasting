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

## C. Tests et validations exécutés

| Contrôle | Résultat constaté |
| --- | --- |
| Suite initiale, PostgreSQL arrêté | 27 réussites, 1 ignoré |
| Suite corrigée, PostgreSQL démarré | **30 réussites, 0 échec, 0 erreur, 0 ignoré** |
| Pipeline historique complet | `run_pipeline.py all` terminé avec code 0 |
| Dépendances | Versions directes conformes ; installation vierge depuis requirements.txt réussie, sans bibliothèques système ; pip check sans conflit dans les deux environnements |
| Environnement vierge | 30 tests réussis dont PostgreSQL ; vérification des artefacts et modèle MLflow du second run réussie |
| Entraînement | Deux exécutions indépendantes, chacune comparant 31 et 63 feuilles ; 63 retenues |
| Reproductibilité | Modèles natifs et CSV validation/test identiques par SHA-256 entre les deux entraînements |
| Métriques | WAPE, MAE, RMSE recalculés indépendamment, globalement et pour J+1..J+15 ; concordance MLflow/CSV |
| Labels et baseline | Rapprochés des données sources avec la précision float32 historique conservée |
| Sérialisation | Prédictions des modèles natif et MLflow identiques sur toutes les lignes validation/test |
| Prévisions futures | 26 730 lignes, clés uniques, valeurs finies/non négatives, magasins et horizons entiers |
| PostgreSQL | Synchronisation de 3 000 888 ventes, sauvegarde rejouée et relecture identique des 26 730 prévisions |
| Registre facultatif | Exécution avec registre et seconde sans registre toutes deux vérifiées |
| Documentation | Liens locaux vérifiés et graphique inspecté ; aucune référence LevelUP comme fonctionnalité |
| Git | Fichiers suivis et exclusions inspectés ; aucun CSV Kaggle, modèle, cache, base ou identifiant secret détecté |

Les deux tests supplémentaires valident les types/métriques et la répétabilité de l'apprentissage. Les tests existants couvrent les données, features, fuite temporelle, splits, métriques, modèle et contraintes/idempotence SQL. Le décompte historique de 28 inclut PostgreSQL : [XML historique](historical/pytest.xml). Le décompte de 27 correspond à son exclusion ; il ne fallait pas les présenter comme la même exécution.

### Mesures réelles sur test

| Modèle | WAPE (%) | MAE | RMSE |
| --- | ---: | ---: | ---: |
| Baseline | 17,73296067 | 84,55667982 | 330,02949732 |
| LightGBM | 16,00122090 | 76,29916614 | 272,77329061 |

Baseline meilleure à J+3, J+5, J+6, J+8, J+10 et J+11 : constat confirmé. Aucune performance imposée ou retouchée. Un rapprochement supplémentaire des exports avec les valeurs brutes de train.csv confirme les mêmes métriques : [précision des labels](raw_label_precision.json). La sélection globale sur validation ne garantit pas une domination à chaque horizon.

La base conserve deux runs (historique et audit), soit 53 460 prévisions au total. Chaque run a 26 730 lignes ; le rejeu du même run n'ajoute pas de doublons. Les tests utilisent rollback. Le serveur local de démonstration a été arrêté après les validations.

Preuves : [manifeste](manifest.json), [manifeste du second entraînement](repeat_manifest.json), [vérification](verification.json), [tests](pytest.xml), [synthèse](validation_summary.json), [rapport Sprint 1](SPRINT1_REPORT.md). Preuves de l’environnement vierge : [tests](clean_pytest.xml), [artefacts](clean_environment_verification.json), [versions transitives Windows](environment-freeze-windows.txt). Cette seconde vérification est postérieure aux modifications documentaires (`verification_git_dirty=true`), mais les empreintes du code sont identiques à celles de l’entraînement. Les logs détaillés restent sous outputs/ et sont exclus de Git.

## D. GitHub et chronologie

- Branche : `main` ; distant : [Mansour10-d/SalesForecastAI](https://github.com/Mansour10-d/SalesForecastAI).
- Ancien commit distant constaté : `2be6c54064b284f6bee30c078b72d01dc5a45cb8`.
- Commit de code évalué : `635c3f54c1958bfb04817782049d6e0e3dfbe5d8` — `feat: finalize Sprint 1 forecasting and strengthen audit reproducibility`.
- Exécution principale : 17/11/2026, 09:46:12–09:48:20 UTC ; `git_dirty=false` constaté à l'exécution, run `9f8be5ab820c4af7821e3b3996b1be7b`.
- Un commit distinct de documentation et preuves suit ce commit de code. Aucun fichier ne prétend contenir son propre hash de commit. Les empreintes des sources du manifeste correspondent au code final ; seules la documentation et les preuves changent ensuite.
- Nouveaux modules suivis : database, evaluation, features, model, splits, tracking, training ; CLI ML/vérificateur ; scripts ; SQL ; tests ML/PostgreSQL ; documentation et configuration Pytest.
- Modifications : .gitignore, README, requirements ; ajout de .env.example. Données Kaggle, outputs et environnement virtuel exclus. Aucune suppression de composant fonctionnel.
- `git push --dry-run origin main` a échoué faute d'authentification utilisable (demande de connexion annulée, saisie du nom d'utilisateur impossible). **Aucune publication n'est déclarée.** Aucune réécriture d'historique ni force push.

Après authentification GitHub avec le compte autorisé, depuis PowerShell :

```powershell
Set-Location 'CHEMIN_DU_CLONE'
git status
git push origin main
git rev-parse HEAD
git ls-remote origin refs/heads/main
```

Les deux derniers hashes doivent être identiques. Vérifier ensuite sur GitHub le README, salesforecast/training.py, sql/001_initial.sql et docs/SPRINT1_REPORT.md. En cas de refus non-fast-forward, récupérer et examiner les changements distants ; ne jamais utiliser --force. Si Git signale « dubious ownership » à cause du propriétaire du bac à sable, ajouter seulement pour cette commande `-c safe.directory="$PWD"` après `git`.

## E. Conformité pédagogique

Les exigences du Sprint 1 sont implémentées et vérifiées dans l'environnement Windows : préparation Favorita, séparation temporelle, baseline, LightGBM global J+1..15, MLflow, PostgreSQL et Pytest anti-fuite. API, UI, Kafka, Airflow, monitoring, CI et cloud restent hors périmètre.

La section LevelUP du cahier des charges, signalée par le porteur du projet, est incohérente avec cet existant. Un paragraphe de remplacement est proposé dans le rapport Sprint 1. Le PDF original n'est pas présent et n'a pas été modifié.

## F. Verdict et limites

**Prêt techniquement à être présenté dans l'environnement validé, mais pas encore publié sur GitHub.** Aucun échec de test ou incohérence de métriques restant dans le périmètre contrôlé. La connexion GitHub est le blocage de livraison : le professeur ne verra pas le Sprint 1 final avant le push.

À vérifier manuellement : authentification/publication, affichage du dépôt distant après push, tâches GitHub Projects (aucun accès connecté, aucun statut modifié), et exécution Linux/macOS (commandes documentées mais non exécutées ici). L'hypothèse de disponibilité des données à la clôture et la généralisation au-delà des 45 jours de test restent des limites expérimentales.
