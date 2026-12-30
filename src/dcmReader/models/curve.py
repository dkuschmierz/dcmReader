"""Definition of a DCM characteristic line."""

from __future__ import annotations

import numpy as np

from dcmReader.models.entry import DcmEntry, _format_data, _MetadataField


class DcmCharacteristicLine(DcmEntry):
    """A one-dimensional payload with an X axis."""

    _type_name = "KENNLINIE"
    _unit_fields = {"EINHEIT_X": "unit_x", "EINHEIT_W": "unit_values"}
    _mapping_fields = {"SSTX": "x_mapping"}

    unit_x: _MetadataField[str | None] = _MetadataField()
    unit_values: _MetadataField[str | None] = _MetadataField()
    x_mapping: _MetadataField[str | None] = _MetadataField()

    @property
    def unit(self):
        return self.unit_values

    @unit.setter
    def unit(self, value):
        self.unit_values = value

    def __init__(self, name: str, **kwargs) -> None:
        super().__init__(name)
        self.coords = (np.empty(0),)
        self.x_dimension: int | None = None

        if "unit" in kwargs:
            kwargs["unit_values"] = kwargs.pop("unit")
        self._configure(**kwargs)

    def __str__(self) -> str:
        (x,) = self.coords
        width = self.x_dimension if self.x_dimension is not None else x.size
        data = []
        if x.size:
            data.append(_format_data("ST/X", x))
        if self.values.size:
            data.append(_format_data("WERT", self.values))
        return self._format_block(f"{self._type_name} {self.name} {width}", data)
