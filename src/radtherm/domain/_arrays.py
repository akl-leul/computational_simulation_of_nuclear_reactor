"""Helpers that make NumPy arrays in result containers validated and read-only."""

from __future__ import annotations

from typing import Any, TypeAlias

import numpy as np
from numpy.typing import ArrayLike, NDArray

__all__ = ["FloatArray", "freeze_array", "set_frozen_attr"]

FloatArray: TypeAlias = NDArray[np.float64]


def freeze_array(name: str, values: ArrayLike, shape: tuple[int, ...]) -> FloatArray:
    """Return a read-only float64 copy of ``values`` after checking its shape.

    Args:
        name: Field name used in the error message.
        values: Input data.
        shape: Required shape.

    Raises:
        ValueError: If the shape differs or the data are not finite.
    """
    arr = np.array(values, dtype=np.float64, copy=True)
    if arr.shape != shape:
        raise ValueError(f"{name} has shape {arr.shape}, expected {shape}")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains non-finite values")
    arr.setflags(write=False)
    return arr


def set_frozen_attr(obj: Any, name: str, value: Any) -> None:
    """Assign an attribute on a frozen dataclass from ``__post_init__``."""
    object.__setattr__(obj, name, value)
