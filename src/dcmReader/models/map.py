"""Definition of a DCM characteristic map."""

from __future__ import annotations

import numpy as np

from dcmReader.models.entry import DcmEntry, _format_data, _MetadataField, _number


class DcmCharacteristicMap(DcmEntry):
    """A two-dimensional payload with coordinates in (Y, X) order."""

    _type_name = "KENNFELD"
    _unit_fields = {"EINHEIT_X": "unit_x", "EINHEIT_Y": "unit_y", "EINHEIT_W": "unit_values"}
    _mapping_fields = {"SSTX": "x_mapping", "SSTY": "y_mapping"}

    unit_x: _MetadataField[str | None] = _MetadataField()
    unit_y: _MetadataField[str | None] = _MetadataField()
    unit_values: _MetadataField[str | None] = _MetadataField()
    x_mapping: _MetadataField[str | None] = _MetadataField()
    y_mapping: _MetadataField[str | None] = _MetadataField()

    @property
    def unit(self):
        return self.unit_values

    @unit.setter
    def unit(self, value):
        self.unit_values = value

    def __init__(self, name: str, **kwargs) -> None:
        super().__init__(name)
        self.values = np.empty((0, 0))
        self.coords = (np.empty(0), np.empty(0))
        self.x_dimension: int | None = None
        self.y_dimension: int | None = None

        if "unit" in kwargs:
            kwargs["unit_values"] = kwargs.pop("unit")
        self._configure(**kwargs)

    def __str__(self) -> str:
        y_axis, x_axis = self.coords
        width = self.x_dimension if self.x_dimension is not None else x_axis.size
        height = self.y_dimension if self.y_dimension is not None else y_axis.size
        if len(y_axis) != len(self.values):
            raise ValueError(f"Map {self.name} needs one value row per Y coordinate")
        data = []
        if x_axis.size:
            data.append(_format_data("ST/X", x_axis))
        for y, row in zip(y_axis, self.values, strict=False):
            data.append(f"  ST/Y          {_number(y)}")
            if row.size:
                data.append(_format_data("WERT", row))
        return self._format_block(f"{self._type_name} {self.name} {width} {height}", data)
