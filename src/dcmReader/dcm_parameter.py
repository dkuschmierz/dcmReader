"""Definition of a DCM scalar parameter."""

from __future__ import annotations

import numpy as np

from dcmReader.dcm_entry import DcmEntry, _MetadataField, _format_data


class DcmParameter(DcmEntry):
    """A scalar WERT or TEXT payload."""

    _unit_fields = {"EINHEIT_W": "unit"}

    unit: _MetadataField[str | None] = _MetadataField()
    _alternate_text: _MetadataField[str | None] = _MetadataField()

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
            self.values = np.asarray(value)
            self._alternate_text = text
        elif self.value is not None:
            self.values = np.asarray(text) if text is not None else np.empty(0)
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
            self.values = np.asarray(text) if text is not None else np.empty(0)

    def __str__(self) -> str:
        if self.values.ndim and self.values.size:
            raise ValueError(f"Scalar parameter {self.name} requires a zero-dimensional payload")
        data = []
        if self.value is not None:
            data.append(_format_data("WERT", self.values.reshape(1)))
        if self.text is not None:
            data.append(_format_data("TEXT", np.asarray([self.text])))
        return self._format_block(f"FESTWERT {self.name}", data)
