import warnings

import numpy as np
import pytest

from app.analytics import averages


@pytest.mark.parametrize("axis", [0, 1])
@pytest.mark.parametrize("shape", [(1, 1), (4, 7), (5, 6), (13, 24)])
def test_equal_to_numpy_with_missing_values(shape: tuple[int, int], axis: int) -> None:
    rng = np.random.default_rng(1)
    for missing in (0, 0.3, 0.9, 1):
        values = rng.normal(0, 100, shape)
        values[rng.random(shape) < missing] = np.nan
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # NumPy warns about columns without values
            expected = np.nanmedian(values, axis=axis), np.nanmean(values, axis=axis)
        np.testing.assert_allclose(averages.median(values, axis), expected[0])
        np.testing.assert_allclose(averages.mean(values, axis), expected[1])
