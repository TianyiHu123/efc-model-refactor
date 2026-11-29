import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
import xarray as xr

from elm.normalize import bounds
from elm.predict import predict_case


class _Model:
    def predict(self, frame):
        return frame['feature'].to_numpy(dtype=float)


class NormalizeTest(unittest.TestCase):
    def test_member_and_shared_bounds(self):
        a = np.array([[2., 8.], [4., 8.]])
        lo, hi = bounds(a, 'shared-reference-minmax', {'lower': [0., 0.], 'upper': [10., 10.]})
        np.testing.assert_allclose((a-lo)/(hi-lo), [[.2, .8], [.4, .8]])
        with self.assertRaises(ValueError):
            bounds(a, 'member-minmax')  # constant second member layer is undefined
        b = np.array([[2., 3.], [4., 8.]])
        lo, hi = bounds(b, 'member-minmax')
        np.testing.assert_allclose((b-lo)/(hi-lo), [[0., 0.], [1., 1.]])

    def test_undefined_reference(self):
        with self.assertRaises(ValueError):
            bounds(np.ones((2, 2)), 'shared-reference-minmax',
                   {'lower': [0., 2.], 'upper': [1., 2.]})

    def test_outcome_selection_retains_lignin_summaries(self):
        table = pd.DataFrame({'Date': pd.to_datetime(['2019-01-01', '2019-01-02']),
                              'soil_layer': [1, 1], 'soil_node_depth_cm': [1., 1.],
                              'feature': [2., 4.]})
        manifest = {'outcomes': ['Lignin', 'Other'], 'bootstrap_models_per_outcome': 2}
        bundle = {'features': ['feature'], 'models': [_Model(), _Model()]}
        with TemporaryDirectory() as tmp, patch('elm.predict.load_manifest', return_value=manifest), \
             patch('elm.predict.joblib.load', return_value=bundle):
            root = Path(tmp)
            all_path = predict_case(table, root, root/'all', 'test', 'ABBY', 'test')
            selected_path = predict_case(table, root, root/'selected', 'test', 'ABBY',
                                         'test', selected_outcomes='Lignin')
            with xr.open_dataset(all_path) as all_ds, xr.open_dataset(selected_path) as selected:
                for name in selected.data_vars:
                    np.testing.assert_array_equal(all_ds[name], selected[name])
                self.assertEqual(selected.attrs['outcomes'], 'Lignin')


if __name__ == '__main__':
    unittest.main()
