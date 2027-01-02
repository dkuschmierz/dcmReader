"""Compatibility facade for the original append-based API."""

from __future__ import annotations

import os

from .document import DcmDocument
from .io import load
from .parser import (
    _ENTRY_TYPES,
    DcmCharacteristicLine,
    DcmCharacteristicMap,
    DcmDistribution,
    DcmFixedCharacteristicLine,
    DcmFixedCharacteristicMap,
    DcmFunction,
    DcmGroupCharacteristicLine,
    DcmGroupCharacteristicMap,
    DcmParameter,
    DcmParameterBlock,
    DcmParser,
)
from .parser import logger as logger
from .writer import dump, dumps


class DcmReader(DcmParser):
    def __init__(self):
        super().__init__(legacy=True)
        self._entries = {k: [] for k in _ENTRY_TYPES}
        self.document = DcmDocument()

    def read(self, file, file_encoding="utf-8", *, strict=False):
        parsed = load(file, encoding=file_encoding, strict=strict, legacy=True, log=logger)
        for e in parsed:
            self._entries[next(k for k, t in _ENTRY_TYPES.items() if type(e) is t)].append(e)
        self._functions_list.extend(parsed.functions)
        if not self.document.layout:
            self.document = parsed
        else:
            self.document.variant_criteria.update(parsed.variant_criteria)
            self.document.module_headers.update(parsed.module_headers)
            for e in parsed:
                self.document.add(e)
            for f in parsed.functions:
                self.document.add(f)

    def _sync(self):
        entries = [e for group in self._entries.values() for e in group]
        if set(entries) != set(self.document) or list(self.document.functions) != self._functions_list:
            previous = self.document
            self.document = DcmDocument(entries + self._functions_list)
            self.document.variant_criteria = previous.variant_criteria
            self.document.module_headers = previous.module_headers
        return self.document

    def write(self, file, file_encoding="utf-8", sort_entries=True, *, mode=None):
        path = os.fspath(file)
        if not path.endswith(".dcm"):
            path += ".dcm"
        dump(self._sync(), path, encoding=file_encoding, mode=mode or ("canonical" if sort_entries else "preserve"))

    def _to_string(self, sort_entries):
        return dumps(self._sync(), mode="canonical" if sort_entries else "preserve")

    def __str__(self):
        return self._to_string(True)

    def get_functions(self) -> list[DcmFunction]:
        """Return all function declarations."""
        return self._functions_list

    def get_parameters(self) -> list[DcmParameter]:
        """Return all scalar parameters."""
        return self._entries["FESTWERT"]

    def get_text_strings(self):
        """Return TEXTSTRING declarations."""
        return self._entries["TEXTSTRING"]

    def get_block_parameters(self) -> list[DcmParameterBlock]:
        """Return all parameter blocks."""
        return self._entries["FESTWERTEBLOCK"]

    def get_characteristic_lines(self) -> list[DcmCharacteristicLine]:
        """Return all characteristic lines."""
        return self._entries["KENNLINIE"]

    def get_fixed_characteristic_lines(self) -> list[DcmFixedCharacteristicLine]:
        """Return all fixed characteristic lines."""
        return self._entries["FESTKENNLINIE"]

    def get_group_characteristic_lines(self) -> list[DcmGroupCharacteristicLine]:
        """Return all group characteristic lines."""
        return self._entries["GRUPPENKENNLINIE"]

    def get_characteristic_maps(self) -> list[DcmCharacteristicMap]:
        """Return all characteristic maps."""
        return self._entries["KENNFELD"]

    def get_fixed_characteristic_maps(self) -> list[DcmFixedCharacteristicMap]:
        """Return all fixed characteristic maps."""
        return self._entries["FESTKENNFELD"]

    def get_group_characteristic_maps(self) -> list[DcmGroupCharacteristicMap]:
        """Return all group characteristic maps."""
        return self._entries["GRUPPENKENNFELD"]

    def get_distributions(self) -> list[DcmDistribution]:
        """Return all standalone distributions."""
        return self._entries["STUETZSTELLENVERTEILUNG"]
