"""Definition of a DCM parameter block."""

from __future__ import annotations

from itertools import groupby

from dcmReader.models.entry import DcmEntry, _format_data, _MetadataField


class DcmParameterBlock(DcmEntry):
    """A vector or a matrix of numeric or text values."""

    _unit_fields = {"EINHEIT_W": "unit"}

    unit: _MetadataField[str | None] = _MetadataField()

    def __init__(self, name: str, **kwargs) -> None:
        super().__init__(name)
        self.x_dimension: int | None = None
        self.y_dimension: int | None = None

        self._configure(**kwargs)

    def __str__(self) -> str:
        matrix = self.y_dimension not in (None, 1) or self.values.ndim == 2
        width = self.x_dimension if self.x_dimension is not None else self.shape[-1]
        height = self.y_dimension if self.y_dimension is not None else self.shape[0]
        header = f"FESTWERTEBLOCK {self.name} {width}"
        if matrix:
            header += f" @ {height}"
        data = []
        rows = self.values if matrix else (self.values,)
        for row in rows:
            for index, (is_text, tokens) in enumerate(groupby(row, key=_is_text)):
                if matrix and index:
                    raise ValueError(f"Matrix row in {self.name} mixes WERT and TEXT")
                data.append(_format_data("TEXT" if is_text else "WERT", tokens, self._quote))
        return self._format_block(header, data)


def _is_text(value: object) -> bool:
    return isinstance(value, str)
