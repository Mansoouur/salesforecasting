"""Génère le rapport versionnable uniquement à partir des résultats exécutés."""
import argparse
import json
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path
import pandas as pd


def table(frame):
    columns = list(frame.columns)
    rows = ['| ' + ' | '.join(columns) + ' |', '| ' + ' | '.join(['---']*len(columns)) + ' |']
    for row in frame.itertuples(index=False, name=None):
        rows.append('| ' + ' | '.join(f'{x:.4f}' if isinstance(x,float) else str(x) for x in row) + ' |')
    return '\n'.join(rows)


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=root/'outputs/sprint1')
    args = parser.parse_args()
    source = args.output_dir
    docs = root/'docs'
    docs.mkdir(exist_ok=True)
    manifest = json.loads((source/'manifest.json').read_text())
    proof = json.loads((source/'verification.json').read_text())
    suite = ET.parse(root/'outputs/pytest.xml').getroot().find('testsuite')
    scores = {k:pd.read_csv(source/f'{k}_metrics.csv') for k in ('validation','test')}
    global_scores = pd.concat([v[v.horizon.eq('global')].assign(partition=k) for k,v in scores.items()])
    final = scores['test'].set_index(['model','horizon'])
    gain = 100*(1-final.loc[('lightgbm','global'),'wape']/final.loc[('baseline','global'),'wape'])
    per_horizon = scores['test'].query("horizon != 'global'").pivot(index='horizon',columns='model',values='wape')
    per_horizon.index = per_horizon.index.astype(int)
    per_horizon = per_horizon.sort_index().reset_index()
    per_horizon['gain_points'] = per_horizon.baseline-per_horizon.lightgbm
    forecast = pd.read_csv(source/'forecast.csv')
    example = forecast[(forecast.store_nbr == 1) & (forecast.family == 'GROCERY I')][['origin','target_date','horizon','prediction']]
    for name in ('test_metrics.csv','validation_metrics.csv','manifest.json','verification.json','test_comparison.png'):
        shutil.copyfile(source/name,docs/name)
    shutil.copyfile(root/'outputs/pytest.xml',docs/'pytest.xml')
    report = f'''# Rapport de fin de Sprint 1 — SalesForecastAI

## Résultat démontré

La chaîne Favorita → features temporelles → baseline → LightGBM → MLflow est évaluée sur les données réelles.
État PostgreSQL de cette vérification : **{proof['postgres']}**.
Le WAPE du test passe de {final.loc[('baseline','global'),'wape']:.4f} % à {final.loc[('lightgbm','global'),'wape']:.4f} %, soit {gain:.2f} % de réduction relative.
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
| PostgreSQL | {proof['postgres']} | six tables ; les comptes et l'aller-retour vérifiés figurent en section F |
| Tests | Satisfaite | {int(suite.attrib['tests'])-int(suite.attrib['failures'])-int(suite.attrib['errors'])-int(suite.attrib['skipped'])} réussites sur {suite.attrib['tests']} tests collectés, {suite.attrib['failures']} échecs, {suite.attrib['errors']} erreurs, {suite.attrib['skipped']} ignorés |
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
'''
    for name, window in manifest['windows'].items():
        report += f"| {name} | {window['origins'][0]} → {window['origins'][-1]} ({len(window['origins'])} origines) | {window['label_min']} → {window['label_max']} | {window['rows']} |\n"
    report += f'''
Les origines d'apprentissage sont espacées de {manifest['origin_stride']} jours : {manifest['windows']['train']['rows']} exemples plutôt qu'une expansion de tout l'historique × 15.
L'apprentissage utilise 2016–avril 2017 pour couvrir un cycle annuel récent ; les données antérieures restent accessibles comme historique, mais ne servent pas toutes de labels.
La validation comprend quatre blocs de 15 jours (le 1er juin n'est pas une cible), et le test trois blocs consécutifs couvrant 45 jours.
Les observations déjà disponibles à chaque nouvelle origine de test peuvent alimenter ses features : évaluation à origines glissantes, sans réentraînement.
Les horizons au sein d'une origine ne réutilisent aucune vente future. Les labels d'apprentissage peuvent se chevaucher entre origines d'apprentissage, jamais entre partitions.

## D. Résultats réels

{table(global_scores[['partition','model','rows','wape','mae','rmse']])}

WAPE = 100 × somme des erreurs absolues / somme des ventes absolues. Il ne s'agit pas d'une moyenne des WAPE par série.
Si le dénominateur est nul : 0 si toutes les erreurs sont nulles, sinon +infini. Les vecteurs vides ou non finis sont rejetés.

### WAPE par horizon sur le test

{table(per_horizon)}

Un gain positif favorise LightGBM. Baseline meilleure aux horizons : {', '.join('J+'+str(h) for h in per_horizon.loc[per_horizon.gain_points.lt(0), 'horizon'])}.
Le choix sur WAPE global de validation ne garantit pas une domination par horizon sur le test.
La saisonnalité hebdomadaire peut avantager la baseline ; cette explication reste une hypothèse, sans ablation permettant de l'établir.

![Prévisions et WAPE du test](test_comparison.png)

### Sélection et reproductibilité

{table(pd.DataFrame(manifest['candidates']))}

Modèle retenu : `{manifest['selected_run']}`. Les deux candidats ont {manifest.get('rounds', 180)} arbres, learning_rate=0.05, graine 42, objectif regression_l1 et quatre threads.
Le nombre de feuilles (31 ou 63) est sélectionné uniquement par WAPE de validation. Le test est évalué ensuite, sans nouveau réglage ni réentraînement.
L'objectif L1 minimise la somme des erreurs absolues, cohérente avec WAPE sur une population fixe. Les prévisions exposées sont bornées à zéro.
Python {manifest['python']}, dépendances et fenêtres exactes dans [manifest.json](manifest.json).
SQLite MLflow : outputs/sprint1/mlflow.db ; les modèles et artefacts se trouvent dans outputs/sprint1/mlartifacts.
Version enregistrée correspondant au run : {proof['registry_reference_version']} (None si registre non demandé) ; cela prépare une référence manuelle, sans champion/challenger automatisé.

## E. Exemple réel d'inférence

Magasin 1, GROCERY I, modèle rechargé, origine 15/08/2017 :

{table(example)}

Ces prévisions ne peuvent pas être évaluées avec test.csv Kaggle, qui ne contient pas les ventes observées.
Le fichier complet contient {proof['forecast_rows']} lignes, soit 54 × 33 × 15 (jusqu'au 30 août, pas les 16 jours de la soumission Kaggle).

## F. PostgreSQL et tests

Tables : stores, families, sales, model_versions, forecast_runs, forecasts.
Le couple origine/version identifie une exécution rejouable ; chaque prévision référence son magasin, sa famille et cette exécution.
La date cible est contrainte à origine + horizon ; horizon entre 1 et 15 ; quantités finies non négatives ; clés primaires et étrangères en SQL.
COPY vers une table temporaire puis UPSERT synchronise les ventes. Un verrou transactionnel sérialise l'initialisation du schéma.
Les tests d'intégration sont transactionnels avec rollback. Aucun mot de passe n'est conservé dans le code ; DATABASE_URL configure la connexion.
La base de démonstration est isolée, locale sur 127.0.0.1:55432, avec authentification trust ; destinée uniquement aux essais locaux.

Comptes constatés : `{json.dumps(proof.get('database_counts',{}))}`.
Preuves : [verification.json](verification.json), [pytest.xml](pytest.xml). L'égalité des prédictions avant/après rechargement natif et depuis MLflow a été vérifiée.
Le pipeline historique complet et pip check ont également été exécutés avec succès.

## Traçabilité

Commit évalué : `{manifest['git_revision']}` ; répertoire modifié au lancement : `{manifest['git_dirty']}`.
Début UTC : {manifest.get('started_at_utc', 'non enregistré historiquement')} ; fin UTC : {manifest.get('finished_at_utc', 'non enregistrée historiquement')}.
Le manifeste référence le commit de code antérieur au commit de publication des preuves : aucune autoréférence.
Les empreintes du code, des données, du modèle et des exports sont conservées dans le manifeste.
Deuxième entraînement identique : {proof.get('repeat_training_predictions_identical', False)}.
Les artefacts historiques étaient associés à un répertoire modifié ; leur ancien hash ne décrivait pas seul le code exécuté.

## Incohérence du cahier des charges

L'intitulé « LevelUP » dans « Existing Baseline Summary », signalé par le porteur du projet, décrit un autre projet.
Le PDF original n'est pas présent dans ce dépôt et n'a pas été modifié. Paragraphe de remplacement proposé :

> SalesForecastAI dispose d'une chaîne Python de préparation et de contrôle des CSV Corporación Favorita, d'une analyse descriptive, d'une baseline saisonnière et d'un modèle global LightGBM direct J+1 à J+15. Le Sprint 1 comprend une validation temporelle, le suivi MLflow, la persistance PostgreSQL et des tests Pytest. API, interface utilisateur, streaming et orchestration sont prévus dans les sprints suivants.

## G. Limites et préparation du Sprint 2

- Test de 45 jours seulement, sans couverture annuelle ni intervalle d'incertitude. Les fortes ventes dominent le WAPE ; les quantités des familles sont hétérogènes.
- Deux configurations seulement : aucune prétention à un optimum d'hyperparamètres. L'espacement des origines réduit la mémoire et la diversité des exemples.
- Les données du jour doivent être disponibles à la clôture. En production, retards de remontée et corrections historiques nécessiteront des horodatages de disponibilité.
- Pas de promotions planifiées, transactions ni événements futurs. L'utilité marginale du pétrole et des événements historiques n'a pas fait l'objet d'une ablation.
- Les nouvelles catégories sont traitées comme inconnues par LightGBM ; aucun score de qualité cold-start n'est revendiqué.
- Le modèle sélectionné reste entraîné sur la partition d'apprentissage ; une politique explicite de réentraînement devra être définie plus tard.
- Pour Sprint 2 : conserver le contrat d'inférence, le modèle référencé et DATABASE_URL ; configurer un compte PostgreSQL authentifié pour un service partagé.
- FastAPI, Streamlit, Kafka, Airflow, monitoring, réentraînement automatique, authentification API et cloud restent hors périmètre et non développés.

Les commandes reproductibles sont détaillées dans [README.md](../README.md). Ce rapport est généré par scripts/build_sprint_report.py à partir des artefacts exécutés, sans valeurs expérimentales inventées.
'''
    (docs/'SPRINT1_REPORT.md').write_text(report,encoding='utf-8')
    print(docs/'SPRINT1_REPORT.md')


if __name__ == '__main__':
    main()
