"""Definition of a DCM function."""

from __future__ import annotations

from dcmReader.dcm_entry import DcmEntry, _MetadataField


class DcmFunction(DcmEntry):
    """A function declaration with metadata and no payload."""

    version: _MetadataField[str | None] = _MetadataField()

    def __init__(self, name: str, version: str | None, description: str | None) -> None:
        super().__init__(name)
        self.version = version
        self.description = description

    def __str__(self) -> str:
        fields = [f"FKT {self.name}"]
        if self.version is not None or self.description is not None:
            fields.append(f'"{self.version or ""}"')
        if self.description is not None:
            fields.append(f' "{self.description}"')
        return " ".join(fields)

    def __lt__(self, other: DcmEntry) -> bool:
        if not isinstance(other, DcmEntry):
            return NotImplemented
        return self.name < other.name
