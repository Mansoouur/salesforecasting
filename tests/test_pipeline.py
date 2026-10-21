"""Tests sur des extraits réels ; cas dégradés uniquement en mémoire."""

import tempfile
import unittest

import pandas as pd

from salesforecast.analysis import sales_statistics
from salesforecast.data import DEFAULT_DATA_DIR, load_data, transform_table, validate_columns
from salesforecast.quality import quality_checks


class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.train = pd.read_csv(DEFAULT_DATA_DIR / 'train.csv', nrows=4000)

    def test_missing_file_is_explicit(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(FileNotFoundError, 'train.csv'):
                load_data(folder, names=['train'])

    def test_missing_column_is_explicit(self):
        with self.assertRaisesRegex(ValueError, 'sales'):
            validate_columns('train', self.train.drop(columns='sales').columns)

    def test_unknown_table(self):
        with self.assertRaisesRegex(ValueError, 'inconnues'):
            load_data(names=['unknown'])

    def test_transform_preserves_rows_values_and_source(self):
        source = self.train.iloc[::-1].copy()
        before = source.copy(deep=True)
        result = transform_table(source)
        pd.testing.assert_frame_equal(source, before)
        expected = before.sort_values('id').reset_index(drop=True)
        expected['date'] = pd.to_datetime(expected['date'])
        pd.testing.assert_frame_equal(result.sort_values('id').reset_index(drop=True),
                                      expected, check_dtype=False)
        self.assertEqual(len(result), len(source))
        self.assertAlmostEqual(result.sales.sum(), source.sales.sum())
        self.assertTrue(result.set_index(['date', 'store_nbr', 'family', 'id']).index.is_monotonic_increasing)
        self.assertTrue(pd.api.types.is_datetime64_any_dtype(result.date))

    def test_invalid_date_is_reported_and_not_silently_lost(self):
        source = self.train.head(4).copy()
        source.loc[0, 'date'] = '2013-02-30'
        checks = quality_checks({'train': source}).set_index('contrôle')
        self.assertEqual(checks.loc['dates invalides hors valeurs manquantes', 'nombre'], 1)
        with self.assertRaisesRegex(ValueError, 'Dates'):
            transform_table(source)

    def test_duplicates_and_negative_sales_are_reported(self):
        source = pd.concat([self.train.head(4), self.train.head(1)], ignore_index=True)
        source.loc[1, 'sales'] = -1
        checks = quality_checks({'train': source}).set_index('contrôle')
        self.assertEqual(checks.loc['doublons de clé excédentaires', 'nombre'], 1)
        self.assertEqual(checks.loc['sales négatif', 'nombre'], 1)
        self.assertEqual(len(source), 5)

    def test_oil_missing_values_are_preserved(self):
        oil = load_data(names=['oil'])['oil']
        result = transform_table(oil)
        self.assertGreater(oil.dcoilwtico.isna().sum(), 0)
        self.assertEqual(result.dcoilwtico.isna().sum(), oil.dcoilwtico.isna().sum())

    def test_aggregation_reconciles_and_flags_partial_month(self):
        stats = sales_statistics(transform_table(self.train))
        total = self.train.sales.sum()
        for key in ('families', 'stores'):
            self.assertAlmostEqual(stats[key]['sum'].sum(), total)
        self.assertAlmostEqual(stats['monthly']['ventes'].sum(), total)
        self.assertAlmostEqual(stats['daily'].sum(), total)
        self.assertTrue(stats['monthly']['mois_incomplet'].all())


if __name__ == '__main__':
    unittest.main()
