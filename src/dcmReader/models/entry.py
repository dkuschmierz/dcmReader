"""Common NumPy-backed data and metadata for DCM entries."""

from __future__ import annotations

from collections.abc import Iterable
from typing import ClassVar, Generic, TypeVar, cast, overload

import numpy as np
from numpy.typing import NDArray

from ..integrations import ArrayTools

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


class DcmEntry(ArrayTools):
    """A named DCM entry with a NumPy payload, coordinates, and metadata."""

    _common_fields: ClassVar[dict[str, str]] = {
        "LANGNAME": "description",
        "DISPLAYNAME": "display_name",
        "FUNKTION": "function",
    }
    _unit_fields: ClassVar[dict[str, str]] = {}
    _mapping_fields: ClassVar[dict[str, str]] = {}

    description: _MetadataField[str | None] = _MetadataField()
    display_name: _MetadataField[str | None] = _MetadataField()
    function: _MetadataField[str | None] = _MetadataField()
    comment: _MetadataField[str | None] = _MetadataField()

    def __init__(self, name: str) -> None:
        self._name = name
        self.extra_lines: list[str] = []
        self.line = 0
        self.values: NDArray = np.empty(0)
        self.coords: tuple[NDArray, ...] = ()
        self.attrs: dict[str, object] = {"variants": {}}

    # Invalidate name indexes lazily, including indexes in filtered collections.
    rename_generation: ClassVar[int] = 0

    @property
    def name(self) -> str:
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        self._name = value
        DcmEntry.rename_generation += 1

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

    _legacy = False

    def _quote(self, value):
        if self._legacy:
            import re

            value = re.sub(r'\\(["\\])', r"\1", value)
        return _quote(value)

    def _format_metadata(self) -> list[str]:
        lines = [f"* {line}" for line in (self.comment or "").splitlines()]
        for field, attr in self._common_fields.items():
            if field == "FUNKTION" and self.variants:
                from ..coding import format_variant

                pairs = [f"{name}={format_variant(value)}" for name, value in self.variants.items()]
                lines.append("  VAR           " + " ".join(pairs))
            value = getattr(self, attr)
            if value is not None:
                # Bare display names must survive whitespace stripping and quote detection in parse_string.
                if (
                    field in ("DISPLAYNAME", "FUNKTION")
                    and value
                    and value == value.strip()
                    and not value.startswith('"')
                ):
                    formatted = value
                else:
                    formatted = self._quote(value)
                lines.append(f"  {field:<14}{formatted}")
        for field, attr in self._unit_fields.items():
            value = getattr(self, attr)
            if value is not None:
                lines.append(f"  {field:<14}{self._quote(value)}")
        for field, attr in self._mapping_fields.items():
            value = getattr(self, attr)
            if value:
                lines.append(f"*{field}   {value}")
        return lines

    def _format_block(self, header: str, data: list[str]) -> str:
        return "\n".join([header, *self._format_metadata(), *data, *self.extra_lines, "END"])

    def __lt__(self, other: DcmEntry) -> bool:
        if not isinstance(other, DcmEntry):
            return NotImplemented
        return self.sort_key() < other.sort_key()

    def sort_key(self):
        return self.function or "", self.description or "", self.name

    def _configure(self, values=None, x=None, y=None, **attrs):
        from .arrays import _as_matrix, _as_vector

        if values is not None:
            data = list(values)
            self.values = (
                _as_matrix(data) if data and isinstance(data[0], (list, tuple, np.ndarray)) else _as_vector(data)
            )
        if x is not None or y is not None:
            if x is None or len(self.coords) != (1 if y is None else 2):
                raise ValueError(f"Invalid coordinate count for {self.name}")
            self.coords = tuple(_as_vector(list(a)) for a in ((y, x) if y is not None else (x,)))
        if values is not None and not hasattr(self, "x_dimension"):
            raise TypeError("Scalar entries require value= or text=")
        if values is not None or x is not None:
            shape = tuple(len(a) for a in self.coords) or self.shape
            for key, length in zip(("x_dimension", "y_dimension"), reversed(shape), strict=False):
                if hasattr(self, key):
                    setattr(self, key, length)
        for key, value in attrs.items():
            if not hasattr(type(self), key):
                raise TypeError(f"Unknown metadata: {key}")
            setattr(self, key, value)


def _quote(value: str) -> str:
    if "\n" in value or "\r" in value:
        raise ValueError("Multiline quoted values are unsupported")
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _format_data(field: str, values: Iterable, quote=_quote) -> str:
    tokens: Iterable[str]
    if field == "TEXT":
        tokens = (quote(value) for value in values)
    elif isinstance(values, np.ndarray) and values.ndim == 1 and values.dtype.kind in "iu":
        tokens = map(str, values.tolist())
    elif isinstance(values, np.ndarray) and values.ndim == 1 and values.dtype.kind == "f" and np.isfinite(values).all():
        tokens = map(str, values)
    else:
        tokens = (_number(value) for value in values)
    return f"  {field:<14}{' '.join(tokens)}"


def _number(value):
    if isinstance(value, (int, np.integer)) and not isinstance(value, bool):
        return str(value)
    if isinstance(value, (float, np.floating)) and np.isfinite(value):
        return str(value)
    raise ValueError(f"Invalid numeric value: {value!r}")
