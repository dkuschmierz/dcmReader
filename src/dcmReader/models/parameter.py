"""Definition of a DCM scalar parameter."""

from __future__ import annotations

import numpy as np

from dcmReader.models.arrays import _as_vector
from dcmReader.models.entry import DcmEntry, _format_data, _MetadataField


class DcmParameter(DcmEntry):
    """A scalar WERT or TEXT payload."""

    _unit_fields = {"EINHEIT_W": "unit"}

    unit: _MetadataField[str | None] = _MetadataField()
    _alternate_text: _MetadataField[str | None] = _MetadataField()

    _type_name = "FESTWERT"

    def __init__(self, name, value=None, text=None, **attrs):
        super().__init__(name)
        self._configure(**attrs)
        if isinstance(value, str):
            text = value
        elif value is not None:
            self.value = value
        if text is not None:
            self.text = text

    @property
    def value(self) -> int | float | None:
        """Return the numeric scalar, if present."""
        if self.shape == ():
            payload = self.values.item()
            if not isinstance(payload, str):
                return payload
        return None

    @value.setter
    def value(self, value: int | float | None) -> None:
        text = self.text
        if value is not None:
            self.values = _as_vector([value]).reshape(())
            self._alternate_text = text
        elif self.value is not None:
            self.values = np.asarray(text, dtype=object) if text is not None else np.empty(0)
            self._alternate_text = None

    @property
    def text(self) -> str | None:
        """Return the text scalar, if present."""
        if self.shape == ():
            payload = self.values.item()
            return payload if isinstance(payload, str) else self._alternate_text
        return None

    @text.setter
    def text(self, text: str | None) -> None:
        if self.value is not None:
            self._alternate_text = text
        else:
            self.values = np.asarray(text, dtype=object) if text is not None else np.empty(0)

    def __str__(self) -> str:
        if self.values.ndim and self.values.size:
            raise ValueError(f"Scalar parameter {self.name} requires a zero-dimensional payload")
        data = []
        if self.value is not None:
            data.append(_format_data("WERT", self.values.reshape(1)))
        if self.text is not None:
            data.append(_format_data("TEXT", np.asarray([self.text]), self._quote))
        name = self.name
        if name != name.strip() or name.startswith('"'):
            name = self._quote(name)
        return self._format_block(f"{self._type_name} {name}", data)


class TextString(DcmParameter):
    _type_name = "TEXTSTRING"
