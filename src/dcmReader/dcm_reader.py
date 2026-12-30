"""Read and write DCM calibration files."""

from __future__ import annotations

import logging
import os
import re
from itertools import chain
from typing import Iterable, Iterator

import numpy as np
from numpy.typing import NDArray

from dcmReader.dcm_characteristic_line import DcmCharacteristicLine
from dcmReader.dcm_characteristic_map import DcmCharacteristicMap
from dcmReader.dcm_distribution import DcmDistribution
from dcmReader.dcm_entry import DcmEntry
from dcmReader.dcm_fixed_characteristic_line import DcmFixedCharacteristicLine
from dcmReader.dcm_fixed_characteristic_map import DcmFixedCharacteristicMap
from dcmReader.dcm_function import DcmFunction
from dcmReader.dcm_group_characteristic_line import DcmGroupCharacteristicLine
from dcmReader.dcm_group_characteristic_map import DcmGroupCharacteristicMap
from dcmReader.dcm_parameter import DcmParameter
from dcmReader.dcm_parameter_block import DcmParameterBlock

logging.basicConfig(format="%(levelname)s: %(message)s", level=logging.DEBUG)
logger = logging.getLogger(__name__)

_COMMENTS = ("!", "*", ".")
_QUOTED_VALUE = r'"((?:[^"\\]|\\.)*)"'
_ENTRY_TYPES = {
    "FESTWERT": DcmParameter,
    "FESTWERTEBLOCK": DcmParameterBlock,
    "KENNLINIE": DcmCharacteristicLine,
    "FESTKENNLINIE": DcmFixedCharacteristicLine,
    "GRUPPENKENNLINIE": DcmGroupCharacteristicLine,
    "KENNFELD": DcmCharacteristicMap,
    "FESTKENNFELD": DcmFixedCharacteristicMap,
    "GRUPPENKENNFELD": DcmGroupCharacteristicMap,
    "STUETZSTELLENVERTEILUNG": DcmDistribution,
}


def _as_array(values: list, elements: Iterable) -> NDArray:
    """Keep mixed text/numbers and integers that would lose precision."""
    array = np.asarray(values)
    if array.dtype.kind in "US" and any(not isinstance(value, str) for value in elements):
        return np.asarray(values, dtype=object)
    if array.dtype.kind == "f" and any(
        isinstance(value, int) and abs(value) > 2**53 for value in elements
    ):
        return np.asarray(values, dtype=object)
    return array


def _as_vector(values: list) -> NDArray:
    return _as_array(values, values)


def _as_matrix(rows: list[list]) -> NDArray:
    if not rows:
        return np.empty((0, 0))
    if all(len(row) == len(rows[0]) for row in rows):
        return _as_array(rows, chain.from_iterable(rows))
    # Keep every malformed row available for inspection and writing.
    ragged = np.empty(len(rows), dtype=object)
    for index, row in enumerate(rows):
        ragged[index] = _as_vector(row)
    return ragged


class DcmReader:
    """Parser for the DCM (Data Conservation Format) format used by Vector and ETAS."""

    def __init__(self) -> None:
        self._file_header = ""
        self._file_header_finished = False
        self._functions_list: list[DcmFunction] = []
        self._entries = {keyword: [] for keyword in _ENTRY_TYPES}

    def parse_variant(self, line: str) -> dict[str, int | float | str]:
        """Parse a numeric or text VAR field."""
        match = re.fullmatch(r"VAR\s+(.*?)=(.*)", line.strip())
        if not match:
            raise ValueError(f"Invalid variant: {line}")
        name, value = match.groups()
        value = value.strip()
        quoted = re.fullmatch(_QUOTED_VALUE, value)
        if quoted:
            return {name.strip(): quoted.group(1)}
        try:
            return {name.strip(): self.convert_value(value)}
        except ValueError:
            return {name.strip(): value.strip('" ')}

    @staticmethod
    def parse_string(line: str) -> str:
        """Parse a text field."""
        value = line.split(maxsplit=1)[1].strip()
        if value.startswith('"') and value.endswith('"'):
            return value[1:-1]
        return value

    def parse_block_parameters(self, line: str) -> list[int | float | str]:
        """Parse a line of WERT, TEXT, or support-point tokens."""
        field, *parts = line.split(maxsplit=1)
        values = parts[0] if parts else ""
        if field == "TEXT":
            if not re.fullmatch(rf"{_QUOTED_VALUE}(?:\s+{_QUOTED_VALUE})*", values.strip()):
                raise ValueError(f"Invalid TEXT values: {line}")
            return re.findall(_QUOTED_VALUE, values)
        if not values.strip():
            raise ValueError(f"Missing values: {line}")
        return [self.convert_value(token) for token in values.split()]

    @staticmethod
    def convert_value(value: str) -> int | float:
        """Convert a DCM number to an int or float."""
        try:
            return int(value)
        except ValueError:
            try:
                number = float(value)
            except ValueError as err:
                raise ValueError(f"Cannot convert {value} from string to number.") from err
        if number.is_integer() and "." not in value:
            return int(number)
        return number

    def write(self, file, file_encoding: str = "utf-8", sort_entries: bool = True) -> None:
        """Write the DCM file, optionally sorting its entries."""
        file = os.fspath(file)
        if not file.endswith(".dcm"):
            file += ".dcm"
        output = self._to_string(sort_entries)
        with open(file, "w", encoding=file_encoding) as dcm_file:
            dcm_file.write(output)

    def read(self, file, file_encoding: str = "utf-8") -> None:
        """Read a DCM file and append the entries to this reader."""
        format_found = False
        with open(file, "r", encoding=file_encoding) as dcm_file:
            for raw_line in dcm_file:
                line = raw_line.strip()
                if line.startswith(_COMMENTS):
                    if not self._file_header_finished:
                        self._file_header += line[1:].strip() + os.linesep
                    continue
                self._file_header_finished = True
                if not line:
                    continue

                keyword, *rest = line.split(maxsplit=1)
                if not format_found:
                    if keyword != "KONSERVIERUNG_FORMAT" or not rest or not re.search(r"\d\.\d", rest[0]):
                        raise ImportError("Incorrect file structure. DCM file format has to be first entry!")
                    format_found = True
                    continue
                if keyword == "FUNKTIONEN":
                    self._read_functions(dcm_file)
                elif keyword in _ENTRY_TYPES:
                    self._entries[keyword].append(self._read_entry(keyword, line, dcm_file))
                else:
                    logger.warning("Unknown line detected\n%s", line)

    @staticmethod
    def _block_lines(source: Iterable[str], name: str) -> Iterator[str]:
        for raw_line in source:
            line = raw_line.strip()
            if line == "END":
                return
            if line:
                yield line
        raise ValueError(f"Missing END for {name}")

    def _read_functions(self, source: Iterable[str]) -> None:
        for line in self._block_lines(source, "FUNKTIONEN"):
            if line.startswith(_COMMENTS):
                continue
            match = re.fullmatch(rf"FKT\s+(.+?)(?:\s+{_QUOTED_VALUE}(?:\s+{_QUOTED_VALUE})?)?", line)
            if not match:
                raise ValueError(f"Invalid function declaration: {line}")
            self._functions_list.append(DcmFunction(*match.groups()))

    def _read_entry(self, keyword: str, header: str, source: Iterable[str]) -> DcmEntry:
        entry_type = _ENTRY_TYPES[keyword]
        _, _, heading = header.partition(keyword)
        heading = heading.strip()
        if not heading:
            raise ValueError(f"Invalid DCM entry header: {header}")
        if entry_type is DcmParameter:
            entry = DcmParameter(self.parse_string(header))
            self._read_parameter(entry, self._data_lines(entry, source))
            return entry
        if entry_type is DcmParameterBlock:
            match = re.fullmatch(r"(.+?)\s+(\d+)(?:\s+@\s+(\d+))?", heading)
        elif issubclass(entry_type, DcmCharacteristicMap):
            match = re.fullmatch(r"(.+?)\s+(\d+)\s+(\d+)", heading)
        else:
            match = re.fullmatch(r"(.+?)\s+(\d+)", heading)
        if not match:
            raise ValueError(f"Invalid DCM entry header: {header}")
        name, width, *height = match.groups()
        entry = entry_type(name)
        entry.x_dimension = int(width)
        data = self._data_lines(entry, source)
        if isinstance(entry, DcmParameterBlock):
            entry.y_dimension = int(height[0]) if height[0] is not None else 1
            self._read_parameter_block(entry, data)
        elif isinstance(entry, DcmCharacteristicMap):
            entry.y_dimension = int(height[0])
            self._read_map(entry, data)
        else:
            self._read_line_or_distribution(entry, data)
        return entry

    def _data_lines(self, entry: DcmEntry, source: Iterable[str]) -> Iterator[tuple[str, str]]:
        # The reader and writer share the entry's DCM field definitions.
        # pylint: disable=protected-access
        fields = {**entry._common_fields, **entry._unit_fields}
        mappings = entry._mapping_fields
        for line in self._block_lines(source, entry.name):
            if line.startswith(_COMMENTS):
                comment = line[1:].strip()
                for field, attr in mappings.items():
                    match = re.search(rf"{field}\s+(.+)", comment)
                    if match:
                        setattr(entry, attr, match.group(1))
                        break
                else:
                    entry.comment = (entry.comment or "") + comment + os.linesep
                continue
            field = line.split(maxsplit=1)[0]
            if field in fields:
                setattr(entry, fields[field], self.parse_string(line))
            elif field == "VAR":
                entry.variants.update(self.parse_variant(line))
            else:
                yield field, line

    def _read_parameter(self, entry: DcmParameter, lines: Iterable[tuple[str, str]]) -> None:
        for field, line in lines:
            if field == "WERT":
                entry.value = self.convert_value(line.split(maxsplit=1)[1])
            elif field == "TEXT":
                entry.text = self.parse_string(line)
            else:
                logger.warning("Unknown parameter field: %s", line)

    def _read_parameter_block(self, entry: DcmParameterBlock, lines: Iterable[tuple[str, str]]) -> None:
        rows = []
        for field, line in lines:
            if field in ("WERT", "TEXT"):
                row = self.parse_block_parameters(line)
                rows.append(row)
                if entry.y_dimension != 1 and len(row) != entry.x_dimension:
                    logger.error("X dimension in %s do not match description!", entry.name)
            else:
                logger.warning("Unknown parameter field: %s", line)
        if entry.y_dimension == 1:
            values = list(chain.from_iterable(rows))
            if len(values) != entry.x_dimension:
                logger.error("X dimension in %s do not match description!", entry.name)
            entry.values = _as_vector(values)
        else:
            if len(rows) != entry.y_dimension:
                logger.error("Y dimension in %s do not match description!", entry.name)
            entry.values = _as_matrix(rows)

    def _read_line_or_distribution(
        self, entry: DcmCharacteristicLine | DcmDistribution, lines: Iterable[tuple[str, str]]
    ) -> None:
        x_axis = []
        values = []
        for field, line in lines:
            if field == "ST/X":
                x_axis.extend(self.parse_block_parameters(line))
            elif field == "WERT" and isinstance(entry, DcmCharacteristicLine):
                values.extend(self.parse_block_parameters(line))
            else:
                logger.warning("Unknown parameter field: %s", line)
        if len(x_axis) != entry.x_dimension:
            logger.error("X dimension in %s do not match description!", entry.name)
        entry.coords = (_as_vector(x_axis),)
        if isinstance(entry, DcmCharacteristicLine):
            if len(values) != entry.x_dimension:
                logger.error("Values dimension in %s does not match description!", entry.name)
            entry.values = _as_vector(values)

    def _read_map(self, entry: DcmCharacteristicMap, lines: Iterable[tuple[str, str]]) -> None:
        x_axis = []
        y_axis = []
        rows = []
        for field, line in lines:
            if field == "ST/X":
                x_axis.extend(self.parse_block_parameters(line))
            elif field == "ST/Y":
                y_axis.append(self.convert_value(line.split(maxsplit=1)[1]))
                rows.append([])
            elif field == "WERT":
                if not rows:
                    raise ValueError(f"Values before stx/sty in {entry.name}")
                rows[-1].extend(self.parse_block_parameters(line))
            else:
                logger.warning("Unknown parameter field: %s", line)
        if len(y_axis) != entry.y_dimension:
            logger.error("Y dimension in %s does not match description!", entry.name)
        if len(x_axis) != entry.x_dimension:
            logger.error("X dimension in %s do not match description!", entry.name)
        for row in rows:
            if len(row) != entry.x_dimension:
                logger.error("Values dimension in %s does not match description!", entry.name)
        entry.coords = (_as_vector(y_axis), _as_vector(x_axis))
        entry.values = _as_matrix(rows)

    def get_functions(self) -> list[DcmFunction]:
        """Return all function declarations."""
        return self._functions_list

    def get_parameters(self) -> list[DcmParameter]:
        """Return all scalar parameters."""
        return self._entries["FESTWERT"]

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

    def _to_string(self, sort_entries: bool) -> str:
        output = ["".join(f"* {line}\n" for line in self._file_header.splitlines())]
        output.append("\nKONSERVIERUNG_FORMAT 2.0\n\nFUNKTIONEN\n")
        functions = sorted(self._functions_list) if sort_entries else self._functions_list
        output.extend(f"  {function}\n" for function in functions)
        output.append("END\n\n")
        entries = list(chain.from_iterable(self._entries.values()))
        if sort_entries:
            entries.sort()
        output.extend(f"\n{entry}\n" for entry in entries)
        return "".join(output)

    def __str__(self) -> str:
        return self._to_string(sort_entries=True)
