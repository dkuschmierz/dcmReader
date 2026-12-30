"""Definition of a DCM support-point distribution."""

from __future__ import annotations

import numpy as np

from dcmReader.models.entry import DcmEntry, _format_data, _MetadataField


class DcmDistribution(DcmEntry):
    """A standalone X axis with no WERT payload."""

    _unit_fields = {"EINHEIT_X": "unit_x"}

    unit_x: _MetadataField[str | None] = _MetadataField()

    def __init__(self, name: str, **kwargs) -> None:
        super().__init__(name)
        self.coords = (np.empty(0),)
        self.x_dimension: int | None = None

        if "values" in kwargs:
            raise TypeError("Use x= for distribution coordinates")
        self._configure(**kwargs)

    def __str__(self) -> str:
        (x,) = self.coords
        width = self.x_dimension if self.x_dimension is not None else x.size
        data = [_format_data("ST/X", x)] if x.size else []
        return self._format_block(f"STUETZSTELLENVERTEILUNG {self.name} {width}", data)
