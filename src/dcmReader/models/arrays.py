"""Loss-aware conversion from DCM tokens into NumPy arrays."""

from collections.abc import Iterable
from itertools import chain

import numpy as np
from numpy.typing import NDArray


class _NumericArray(np.ndarray):
    """Check indexed edits before NumPy casts them to the destination dtype."""

    def _inplace(self, operation, other):
        if self.dtype.kind in "iu" and np.asarray(other).dtype.kind in "iub":
            # Compute in Python integers so overflow is visible before any write.
            result = operation(np.asarray(self), np.asarray(other), dtype=object)
            self[...] = result
        else:
            operation(self, other, out=self)
        return self

    # NumPy overloads the corresponding binary operators by dtype and shape.
    def __iadd__(self, other):  # type: ignore[misc]
        return self._inplace(np.add, other)

    def __isub__(self, other):  # type: ignore[misc]
        return self._inplace(np.subtract, other)

    def __imul__(self, other):  # type: ignore[misc]
        return self._inplace(np.multiply, other)

    def __setitem__(self, key, value):
        if self.dtype.kind in "iuf" and not (isinstance(value, np.ndarray) and value.dtype == self.dtype):
            # Keep mixed Python sequences exact until each element has been checked.
            original = np.asarray(value, dtype=object)
            converted = original.astype(self.dtype)
            for before, after in zip(original.flat, converted.flat, strict=True):
                if isinstance(before, np.generic):
                    before = before.item()
                # Python compares integers and floats without rounding the integer.
                if before != after.item():
                    raise ValueError(f"Cannot store {before!r} in {self.dtype} without loss")
            value = converted
        super().__setitem__(key, value)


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
    return array.view(_NumericArray) if array.dtype.kind in "iuf" else array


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
