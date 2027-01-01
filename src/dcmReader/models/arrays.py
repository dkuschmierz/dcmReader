"""Loss-aware conversion from DCM tokens into NumPy arrays."""

from collections.abc import Iterable
from itertools import chain

import numpy as np
from numpy.typing import NDArray


def _as_array(values: list, elements: Iterable) -> NDArray:
    """Preserve editable text, mixed types and large integer precision."""
    array = np.asarray(values)
    # Fixed-width strings silently truncate longer in-place edits.
    if array.dtype.kind in "US":
        return np.asarray(values, dtype=object)
    if array.dtype.kind == "f" and any(
        isinstance(value, (int, np.integer)) and abs(int(value)) > 2**53 for value in elements
    ):
        return np.asarray(values, dtype=object)
    return array


def _as_vector(values: list) -> NDArray:
    return _as_array(values, values)


def _as_matrix(rows: list[list]) -> NDArray:
    if not rows:
        return np.empty((0, 0))
    if all(len(row) == len(rows[0]) for row in rows):
        return _as_array(rows, chain.from_iterable(rows))
    # Keep every malformed row available for inspection and writing.
    ragged = np.empty(len(rows), dtype=object)
    for index, row in enumerate(rows):
        ragged[index] = _as_vector(row)
    return ragged
