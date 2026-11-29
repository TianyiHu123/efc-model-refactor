import unittest

import numpy as np

from elm.normalize import bounds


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


if __name__ == '__main__':
    unittest.main()
