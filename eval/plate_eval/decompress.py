"""Amendment 6: the linear de-compression (dc) of a meal's predicted total.

The model shrinks totals toward the middle: on the sample, an OLS fit of predicted on reference
kcal has a slope below 1. dc inverts that fit above the point where the fitted line crosses the
diagonal, so it raises only large totals and leaves the rest as they are. correct is the function
the app would port; the fits run on arrays whose last axis is the dishes, so one call fits every
bootstrap resample at once."""

import numpy as np


def fit(ref: np.ndarray, pred: np.ndarray, ok: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """OLS pred = a + b * ref over the dishes where ok is true, along the last axis. NaN where
    fewer than two such dishes have different references, which makes correct the identity."""
    n = ok.sum(axis=-1)
    x = np.where(ok, ref, 0.0)
    y = np.where(ok, pred, 0.0)
    sx, sy = x.sum(axis=-1), y.sum(axis=-1)
    spread = n * (x * x).sum(axis=-1) - sx * sx
    with np.errstate(divide="ignore", invalid="ignore"):
        b = np.where(spread > 0, (n * (x * y).sum(axis=-1) - sx * sy) / spread, np.nan)
        a = (sy - b * sx) / n
    return a, b


def correct(pred: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """The corrected total: pred up to the crossing a / (1 - b), (pred - a) / b above it, so the
    function is continuous and increasing. The identity unless 0 < b < 1 and a > 0, where the
    crossing is positive and the inverse raises the totals above it."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)  # 1 - b may be 0
    with np.errstate(divide="ignore", invalid="ignore"):
        active = (a > 0) & (b > 0) & (b < 1)
        crossing = a / (1 - b)
        return np.where(active & (pred > crossing), (pred - a) / b, pred)


def folds(n: int, seed: int, k: int) -> np.ndarray:
    """The fold of each dish, in sample order: k folds of sizes that differ by at most one."""
    return np.random.default_rng(seed).permutation(n) % k


def cross_fit(
    ref: np.ndarray, pred: np.ndarray, ok: np.ndarray, fold: np.ndarray
) -> tuple[np.ndarray, list[tuple[float, float]]]:
    """Each dish corrected by the fit on the ok dishes of the other folds, so no fit scores its
    own dish. Returns the corrected totals and the (a, b) of each fold."""
    out = pred.copy()
    fits = []
    for k in range(int(fold.max()) + 1):
        held = fold == k
        a, b = fit(ref, pred, ok & ~held)
        out[held] = correct(pred[held], a, b)
        fits.append((float(a), float(b)))
    return out, fits
