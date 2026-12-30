"""Common NumPy-backed data and metadata for DCM entries."""

from __future__ import annotations

from typing import ClassVar, Generic, Iterable, TypeVar, cast, overload

import numpy as np
from numpy.typing import NDArray


_T = TypeVar("_T")


class _MetadataField(Generic[_T]):
    """Expose a named attribute backed by the entry's attrs dictionary."""

    name = ""

    def __set_name__(self, owner: type, name: str) -> None:
        self.name = name

    @overload
    def __get__(self, entry: None, owner: type) -> _MetadataField[_T]: ...

    @overload
    def __get__(self, entry: DcmEntry, owner: type) -> _T: ...

    def __get__(self, entry: DcmEntry | None, owner: type) -> _T | _MetadataField[_T]:
        if entry is None:
            return self
        return cast("_T", entry.attrs.get(self.name))

    def __set__(self, entry: DcmEntry, value: _T) -> None:
        entry.attrs[self.name] = value


class DcmEntry:
    """A named DCM entry with a NumPy payload, coordinates, and metadata."""

    _common_fields: ClassVar[dict[str, str]] = {
        "LANGNAME": "description",
        "FUNKTION": "function",
        "DISPLAYNAME": "display_name",
    }
    _unit_fields: ClassVar[dict[str, str]] = {}
    _mapping_fields: ClassVar[dict[str, str]] = {}

    description: _MetadataField[str | None] = _MetadataField()
    display_name: _MetadataField[str | None] = _MetadataField()
    function: _MetadataField[str | None] = _MetadataField()
    comment: _MetadataField[str | None] = _MetadataField()
    def __init__(self, name: str) -> None:
        self.name = name
        self.values: NDArray = np.empty(0)
        self.coords: tuple[NDArray, ...] = ()
        self.attrs: dict[str, object] = {"variants": {}}

    @property
    def variants(self) -> dict[str, int | float | str]:
        """Return the mapping of variant names to values."""
        return cast("dict[str, int | float | str]", self.attrs.setdefault("variants", {}))

    @variants.setter
    def variants(self, variants: dict[str, int | float | str]) -> None:
        self.attrs["variants"] = variants

    @property
    def shape(self) -> tuple[int, ...]:
        """Return the shape of the stored payload."""
        return self.values.shape

    def _format_metadata(self) -> list[str]:
        lines = [f"* {line}" for line in (self.comment or "").splitlines()]
        for field, attr in self._common_fields.items():
            value = getattr(self, attr)
            if value is not None:
                formatted = value if field == "DISPLAYNAME" else f'"{value}"'
                lines.append(f"  {field:<14}{formatted}")
        for field, attr in self._unit_fields.items():
            value = getattr(self, attr)
            if value is not None:
                lines.append(f'  {field:<14}"{value}"')
        for field, attr in self._mapping_fields.items():
            value = getattr(self, attr)
            if value:
                lines.append(f"*{field}   {value}")
        return lines

    def _format_block(self, header: str, data: list[str]) -> str:
        variants = []
        for name, value in self.variants.items():
            formatted = _quote(value) if isinstance(value, str) else str(value)
            variants.append(f"  VAR           {name}={formatted}")
        return "\n".join([header, *self._format_metadata(), *data, *variants, "END"])

    def __lt__(self, other: DcmEntry) -> bool:
        if not isinstance(other, DcmEntry):
            return NotImplemented
        if None not in (self.function, other.function, self.description, other.description):
            return self.function < other.function and self.description < other.description
        return self.name < other.name


def _quote(value: str) -> str:
    return f'"{value}"'


def _format_data(field: str, values: Iterable) -> str:
    if field == "TEXT":
        tokens = (_quote(value) for value in values)
    else:
        tokens = (str(value) for value in values)
    return f"  {field:<14}{' '.join(tokens)}"
