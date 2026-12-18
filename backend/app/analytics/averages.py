"""Averages that skip missing values. NumPy has the same functions, but they are slow for the many
small arrays of a forecast: these handle all columns at once."""

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]


def mean(values: FloatArray, axis: int) -> FloatArray:
    """NaN where nothing was measured."""
    known = np.isfinite(values)
    count = known.sum(axis=axis)
    total = np.where(known, values, 0).sum(axis=axis)
    result: FloatArray = np.where(count > 0, total / np.maximum(count, 1), np.nan)
    return result


def median(values: FloatArray, axis: int) -> FloatArray:
    """NaN where nothing was measured."""
    ordered = np.sort(values, axis=axis)  # NaN last
    count = np.expand_dims(np.isfinite(values).sum(axis=axis), axis)
    low = np.take_along_axis(ordered, np.maximum(count - 1, 0) // 2, axis=axis)
    high = np.take_along_axis(ordered, count // 2, axis=axis)
    result: FloatArray = np.squeeze((low + high) / 2, axis=axis)
    return result
