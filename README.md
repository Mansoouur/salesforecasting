# SalesForecastAI

Première chaîne Python de chargement, diagnostic, transformation et analyse du dataset Favorita. Les CSV originaux restent dans `store-sales-time-series-forecasting/` et sont uniquement lus. Aucun notebook, modèle ou service externe n'est nécessaire.

## Données

Télécharger les CSV de la compétition [Store Sales - Time Series Forecasting](https://www.kaggle.com/competitions/store-sales-time-series-forecasting/data) et les placer dans `store-sales-time-series-forecasting/`. Les données ne sont pas incluses dans le dépôt ; elles sont nécessaires pour exécuter la chaîne et les tests.

Dimensions vérifiées sur les fichiers fournis :

| Fichier | Lignes × colonnes | Grain, colonnes et rôle |
|---|---:|---|
| `train.csv` | 3 000 888 × 6 | Jour × magasin × famille ; `id`, `date`, `store_nbr`, `family`, `sales`, `onpromotion`. Historique du 01/01/2013 au 15/08/2017. |
| `test.csv` | 28 512 × 5 | Même grain, sans `sales` ; horizon du 16 au 31/08/2017. |
| `stores.csv` | 54 × 5 | Un magasin par `store_nbr` ; `city`, `state`, `type`, `cluster`. |
| `transactions.csv` | 83 488 × 3 | Magasin/jour ; `date`, `store_nbr`, `transactions`, du 01/01/2013 au 15/08/2017. |
| `oil.csv` | 1 218 × 2 | `date`, `dcoilwtico` (prix du pétrole) ; du 01/01/2013 au 31/08/2017. |
| `holidays_events.csv` | 350 × 6 | Événement ; `date`, `type`, `locale`, `locale_name`, `description`, `transferred` ; du 02/03/2012 au 26/12/2017. Plusieurs événements peuvent partager une date. |
| `sample_submission.csv` | 28 512 × 2 | `id`, `sales` ; modèle de soumission Kaggle, sans ventes observées. |

`sales` est une quantité, parfois fractionnaire, pas un chiffre d'affaires. Les familles peuvent utiliser des unités différentes : les classements en quantités ne mesurent pas leur valeur économique. `onpromotion` compte les articles en promotion dans la famille ; ce n'est pas un booléen. Les transactions ne sont pas des quantités vendues par famille.

Relations futures : magasins sur `store_nbr`, transactions sur `(date, store_nbr)`, pétrole sur `date`, prédictions/soumission sur `id`. Les jours fériés doivent être filtrés selon leur portée (`locale`, ville/État) et leur transfert avant agrégation et jointure. Une jointure brute sur leur date multiplierait certaines lignes de ventes. Les transactions futures ne sont pas fournies : ne pas en faire une variable supposée connue pour l'horizon de prévision.

## Organisation

- `salesforecast/data.py` : présence des fichiers, schémas, lecture compacte, conversion des dates et nombres, tri stable.
- `salesforecast/quality.py` : diagnostics non destructifs, clés, valeurs, calendrier et couverture entre tables.
- `salesforecast/analysis.py` : statistiques et graphique des ventes.
- `run_pipeline.py` : commandes des quatre étapes et exécution complète.
- `tests/test_pipeline.py` : tests des fonctions importantes sur des extraits réels. Les cas invalides sont introduits uniquement en mémoire ; aucun dataset fictif n'est créé.

Les fonctions retournent des DataFrames ou des statistiques réutilisables. Exemple de réutilisation :

```python
from salesforecast.data import load_data, transform_table

tables = load_data(names=['train', 'stores'])
train = transform_table(tables['train'])
```

Le chargement conserve les dates sous forme de catégories compactes ; `transform_table` les convertit en dates et réduit la taille des entiers sans tronquer les valeurs. Les ventes restent en `float64`. Le DataFrame historique chargé occupe environ 100,26 Mio ; ce chiffre n'est pas le pic mémoire du processus, qui augmente lors des tris et contrôles. Aucun export des trois millions de lignes n'est produit.

## Exécution dans VS Code

Ouvrir le dossier du projet dans VS Code, puis son terminal PowerShell. Environnement vérifié : Python 3.14.5, pandas 3.0.3, matplotlib 3.11.0. Les versions de dépendances sont fixées dans `requirements.txt`.

Pour isoler les dépendances (une seule fois, Python 3.11 ou plus récent) :

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Dans VS Code, choisir `.venv\Scripts\python.exe` avec **Python: Select Interpreter**. Les commandes suivantes utilisent directement cet interpréteur et ne nécessitent pas d'activer PowerShell :

```powershell
.\.venv\Scripts\python.exe run_pipeline.py all
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

La chaîne a été vérifiée avec le Python déjà installé : `python run_pipeline.py all` et `python -m unittest discover -s tests -v`. Ces commandes conviennent aussi si les dépendances sont déjà disponibles. Huit tests passent.

Le graphique est généré dans `outputs/ventes_journalieres.png`. C'est le seul fichier de résultat créé par la chaîne. `--data-dir CHEMIN` permet de changer de source et `--output-dir CHEMIN` de choisir la destination du graphique.

## Résultats et limites vérifiés

- Historique : **54 magasins, 33 familles, 1 684 jours observés**, 3 000 888 lignes. Les jours présents ont chacun 1 782 lignes, sans doublon de clé.
- Aucun doublon exact, doublon de clé attendue, date non interprétable, vente négative ou référence à un magasin inconnu détecté. Cela ne prouve pas l'absence de toute anomalie métier.
- Pétrole : **43 valeurs manquantes sur 1 218 (3,53 %)**. Avant la préparation des variables : définir une règle d'imputation temporelle sans utiliser d'information future. Les dates sans ligne dans `oil.csv` doivent aussi être traitées lors de l'alignement au calendrier quotidien.
- Ventes à zéro : **939 130 lignes (31,30 %)**, conservées. Leur présence ne permet pas à elle seule de distinguer absence de demande, fermeture ou indisponibilité.
- Ventes élevées : **2 912 lignes** strictement au-dessus du quantile 99,9 % de leur famille, calculé sur tout l'historique. Signal exploratoire, pas preuve d'erreur ni seuil à réutiliser tel quel dans une validation temporelle.
- Calendrier : **25 décembre 2013, 2014, 2015 et 2016 absents**. Ne pas interpréter automatiquement ces absences comme des ventes nulles.
- Transactions : **7 448 couples magasin/jour sur 90 936 (8,19 %)** présents dans les ventes sans ligne correspondante dans les transactions. Priorité moyenne avant jointure ; leur cause n'est pas établie.
- Somme historique de `sales` : **1 073 644 952,2031** ; médiane par ligne : **11** ; maximum : **124 717**. Famille en tête en quantités cumulées : **GROCERY I** ; magasin : **44**. Ces classements ne sont pas des classements de rentabilité.
- Août 2017 contient **15 jours** dans le train : son total n'est pas directement comparable à un mois complet. Le tableau mensuel affiche le nombre de jours observés et une moyenne par jour observé.
- Le graphique montre les totaux journaliers et une moyenne mobile sur 28 jours complets. Les jours absents restent manquants ; les interruptions de la moyenne mobile ne sont pas des ventes nulles. L'évolution agrégée ne permet pas d'attribuer une cause aux changements observés.

La conversion et le tri préservent les nombres de lignes, les valeurs manquantes et la somme des ventes. Le nettoyage approfondi, les jointures et les variables de prévision seront intégrés progressivement aux modules du projet. Aucun entraînement ni service externe n’est implémenté à ce stade.
