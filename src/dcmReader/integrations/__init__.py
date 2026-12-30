"""Adapters import optional dependencies only when requested."""

import numpy as np

from ..exceptions import DcmDimensionError


class ArrayTools:
    @property
    def dims(self):
        return ("y", "x")[-len(self.coords) :] if self.coords else {0: (), 1: ("x",), 2: ("y", "x")}[self.ndim]

    @property
    def ndim(self):
        return self.values.ndim

    @property
    def size(self):
        return self.values.size

    @property
    def dtype(self):
        return self.values.dtype

    @property
    def x(self):
        return self.coords[-1]

    @property
    def y(self):
        return self.coords[-2]

    def _checked(self):
        if (
            self.coords
            and tuple(len(a) for a in self.coords) != self.shape
            or (self.ndim == 1 and any(isinstance(v, np.ndarray) for v in self.values))
        ):
            raise DcmDimensionError(f"{self.name}: expected rectangular values matching coordinates")
        return dict(zip(self.dims, self.coords, strict=False))

    def to_xarray(self):
        from .xarray import to_xarray

        return to_xarray(self)

    def to_dataframe(self):
        from .pandas import to_dataframe

        return to_dataframe(self)

    def plot(self, **kwargs):
        return self.to_xarray().plot(**kwargs)

    def interpolate(self, x, y=None):
        """Linear interpolation on strictly increasing axes, no extrapolation."""
        self._checked()
        if len(self.coords) != (1 if y is None else 2):
            raise DcmDimensionError("Provide x for a curve or x and y for a map")
        for axis, point in zip(self.coords, (x,) if y is None else (y, x), strict=False):
            a = np.asarray(axis, dtype=float)
            if len(a) < 2 or not np.isfinite(a).all() or not (np.diff(a) > 0).all():
                raise ValueError("Expected finite, strictly increasing axes with at least two points")
            if not np.all((point >= a[0]) & (point <= a[-1])):
                raise ValueError("Interpolation point outside axis bounds")
        if y is None:
            return np.interp(x, self.x, self.values)
        from scipy.interpolate import RegularGridInterpolator

        return RegularGridInterpolator(self.coords, self.values)((y, x))
