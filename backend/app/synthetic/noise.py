import numpy as np
import numpy.typing as npt

Floats = npt.NDArray[np.float64]


def hourly_ar1(rng: np.random.Generator, days: Floats, phi: float = 0.8) -> Floats:
    """Autocorrelated noise with mean 0 and variance 1 at hourly points, interpolated between."""
    hours = int(np.ceil(days[-1] * 24)) + 2
    shocks = (rng.standard_normal(hours) * np.sqrt(1 - phi**2)).tolist()
    state = float(rng.standard_normal())
    values = []
    for shock in shocks:
        state = phi * state + shock
        values.append(state)
    return np.asarray(np.interp(days * 24, np.arange(hours), values))
