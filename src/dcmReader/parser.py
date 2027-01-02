"""Read and write DCM calibration files."""

from __future__ import annotations

import logging
import math
import re
from collections.abc import Iterable, Iterator
from decimal import Decimal
from itertools import chain

from dcmReader.models.block import DcmParameterBlock
from dcmReader.models.curve import DcmCharacteristicLine
from dcmReader.models.distribution import DcmDistribution
from dcmReader.models.entry import DcmEntry
from dcmReader.models.fixed_characteristic_line import DcmFixedCharacteristicLine
from dcmReader.models.fixed_characteristic_map import DcmFixedCharacteristicMap
from dcmReader.models.function import DcmFunction
from dcmReader.models.group_characteristic_line import DcmGroupCharacteristicLine
from dcmReader.models.group_characteristic_map import DcmGroupCharacteristicMap
from dcmReader.models.map import DcmCharacteristicMap
from dcmReader.models.parameter import DcmParameter, TextString

from . import coding
from .exceptions import DcmParseError, DcmUnsupportedFormatError
from .models.arrays import _as_matrix, _as_vector

logger = logging.getLogger("dcmReader.dcm_reader")
_COMMENTS = ("!", "*", ".")
_QUOTED_VALUE = coding.QUOTED
_ENTRY_TYPES: dict[
    str,
    type[DcmParameter]
    | type[DcmParameterBlock]
    | type[DcmCharacteristicMap]
    | type[DcmCharacteristicLine]
    | type[DcmDistribution],
] = {
    "TEXTSTRING": TextString,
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


class Source:
    """Track physical locations and capture one source block at a time."""

    def __init__(self, stream):
        self.stream = iter(stream)
        self.number = 0
        self.raw = []

    def __iter__(self) -> Iterator[str]:
        return self

    def __next__(self) -> str:
        line = next(self.stream)
        self.number += 1
        self.raw.append(line)
        return line


class DcmParser:
    legacy = False

    def __init__(self, legacy=False, log=logger):
        self.logger = log
        self.legacy = legacy
        self.version = ""
        self.issues = []
        self.layout = []
        self._functions_list = []
        self.variant_criteria = {}
        self.module_headers = {}

    def decode(self, text):
        if self.legacy or text is None:
            return text
        return re.sub(r'\\(["\\])', r"\1", text)

    def parse(self, stream, *, capture=True, select=None):
        source = Source(stream)
        label = getattr(stream, "name", "<string>")
        context = ""
        module = None
        seen = set()
        try:
            for raw in source:
                line = raw.strip()
                start = source.number
                context = line.split(maxsplit=2)[1] if len(line.split()) > 1 else line
                record = None
                if line and not line.startswith(_COMMENTS):
                    keyword, *rest = line.split(maxsplit=1)
                    if keyword != "MODULKOPF":
                        module = None
                    if keyword in ("FUNKTIONEN", "VARIANTENKODIERUNG"):
                        if rest or keyword in seen:
                            self.issues.append((start, f"Invalid or duplicate {keyword}"))
                        seen.add(keyword)
                    if not self.version:
                        if keyword != "KONSERVIERUNG_FORMAT" or not rest or not re.fullmatch(r"\d+\.\d+", rest[0]):
                            raise DcmUnsupportedFormatError(f"{label}:{start}: invalid format declaration")
                        self.version = rest[0]
                        record = "version"
                    elif keyword == "VARIANTENKODIERUNG":
                        self._read_criteria(source)
                        record = "criteria"
                    elif keyword == "MODULKOPF":
                        match = coding.MODULE.fullmatch(line)
                        if not match or not (match[1] or module):
                            raise ValueError(f"Invalid module header: {line}")
                        if match[1]:
                            module = match[1]
                            if module in self.module_headers:
                                self.issues.append((start, f"Duplicate module header {module}"))
                            record = "module " + module
                        self.module_headers.setdefault(module, []).append(self.decode(match[2]))
                        if not record and capture:
                            while self.layout[-1][0] is None:
                                source.raw.insert(0, self.layout.pop()[1])
                            record, previous = self.layout.pop()
                            source.raw.insert(0, previous)
                    elif keyword == "FUNKTIONEN":
                        before = len(self._functions_list)
                        self._read_functions(source)
                        record = tuple(self._functions_list[before:])
                    elif keyword in _ENTRY_TYPES:
                        record = self._read_entry(keyword, line, source)
                        record.line = start
                        record._legacy = self.legacy
                        if select is not None and not select(record):
                            source.raw.clear()
                            continue
                    else:
                        self.issues.append((start, f"Unknown declaration: {line}"))
                        self.logger.warning("Unknown declaration: %s", line)
                if capture:
                    self.layout.append((record, "".join(source.raw)))
                source.raw.clear()
                if isinstance(record, DcmEntry):
                    yield record
            if not self.version:
                raise DcmUnsupportedFormatError(f"{label}: missing format declaration")
        except DcmUnsupportedFormatError:
            raise
        except (ValueError, IndexError, OverflowError) as err:
            raise DcmParseError(f"{label}:{source.number} {context}: {err}") from err

    def _read_criteria(self, source):
        for line in self._block_lines(source, "VARIANTENKODIERUNG"):
            if line.startswith(_COMMENTS):
                continue
            match = re.fullmatch(rf"KRITERIUM\s+({coding.IDENTIFIER})\s+(.+)", line)
            if not match:
                raise ValueError(f"Invalid criterion: {line}")
            if match[1] in self.variant_criteria:
                self.issues.append((source.number, f"Duplicate criterion {match[1]}"))
            self.variant_criteria[match[1]] = list(coding.tokens(match[2], self))
        if not self.variant_criteria:
            self.issues.append((source.number, "Empty variant coding"))

    def parse_variant(self, line: str) -> dict[str, int | float | str]:
        parts = line.split(maxsplit=1)
        if len(parts) != 2 or parts[0] != "VAR":
            raise ValueError(f"Invalid variant: {line}")
        result = {}
        for name, value in coding.tokens(parts[1], self, assignments=True):
            if name in result:
                raise ValueError(f"Duplicate variant {name}")
            result[name] = value
        return result

    def parse_string(self, line: str) -> str:
        """Parse a text field."""
        value = line.split(maxsplit=1)[1].strip()
        if value.startswith('"'):
            if not re.fullmatch(_QUOTED_VALUE, value):
                raise ValueError(f"Malformed string: {line}")
            return self.decode(value[1:-1])
        return value

    def parse_block_parameters(self, line: str) -> list[int | float | str]:
        """Parse a line of WERT, TEXT, or support-point tokens."""
        field, *parts = line.split(maxsplit=1)
        values = parts[0] if parts else ""
        if field == "TEXT":
            if not re.fullmatch(rf"{_QUOTED_VALUE}(?:\s+{_QUOTED_VALUE})*", values.strip()):
                raise ValueError(f"Invalid TEXT values: {line}")
            return [self.decode(v) for v in re.findall(_QUOTED_VALUE, values)]
        if not values.strip():
            raise ValueError(f"Missing values: {line}")
        return [self.convert_value(token) for token in values.split()]

    @staticmethod
    def convert_value(value: str) -> int | float:
        """Convert a DCM number to an int or float."""
        if not coding.NUMBER.fullmatch(value):
            raise ValueError(f"Cannot convert {value} from string to number.")
        try:
            return int(value)
        except ValueError:
            try:
                number = float(value)
            except ValueError as err:
                raise ValueError(f"Cannot convert {value} from string to number.") from err
        if not math.isfinite(number):
            raise ValueError(f"Non-finite number: {value}")
        if "e" in value.lower() or abs(number) >= 2**53 or number == 0:
            exact = Decimal(value)
            if exact == exact.to_integral_value() and ("e" in value.lower() or abs(number) >= 2**53):
                return int(exact)
            if number == 0 and exact:
                raise ValueError(f"Underflow: {value}")
        return number

    @staticmethod
    def _block_lines(source: Source, name: str) -> Iterator[str]:
        for raw_line in source:
            line = raw_line.strip()
            if line == "END":
                return
            if line:
                yield line
        raise ValueError(f"Missing END for {name}")

    def _read_functions(self, source: Source) -> None:
        for line in self._block_lines(source, "FUNKTIONEN"):
            if line.startswith(_COMMENTS):
                continue
            match = re.fullmatch(rf"FKT\s+(.+?)(?:\s+{_QUOTED_VALUE}(?:\s+{_QUOTED_VALUE})?)?", line)
            if not match:
                raise ValueError(f"Invalid function declaration: {line}")
            if '"' in match[1]:
                raise ValueError(f"Malformed function declaration: {line}")
            if match[2] is None:
                self.issues.append((source.number, "Missing FKT version"))
            function = DcmFunction(match[1], self.decode(match[2]), self.decode(match[3]))
            function._legacy = self.legacy
            function.line = source.number
            self._functions_list.append(function)

    def _read_entry(self, keyword: str, header: str, source: Source) -> DcmEntry:
        entry_type = _ENTRY_TYPES[keyword]
        _, _, heading = header.partition(keyword)
        heading = heading.strip()
        if not heading:
            raise ValueError(f"Invalid DCM entry header: {header}")
        if issubclass(entry_type, DcmParameter):
            if not heading.startswith('"') and not coding.NAME.fullmatch(heading):
                self.issues.append((source.number, f"Invalid parameter name {heading}"))
            scalar = entry_type(self.parse_string(header))
            self._read_parameter(scalar, self._data_lines(scalar, source))
            return scalar
        if entry_type is DcmParameterBlock:
            match = re.fullmatch(r"(.+?)\s+([0-9]+)(?:\s+@\s+([0-9]+))?", heading)
        elif issubclass(entry_type, DcmCharacteristicMap):
            match = re.fullmatch(r"(.+?)\s+([0-9]+)\s+([0-9]+)", heading)
        else:
            match = re.fullmatch(r"(.+?)\s+([0-9]+)", heading)
        if not match:
            raise ValueError(f"Invalid DCM entry header: {header}")
        name, width, *height = match.groups()
        if not coding.NAME.fullmatch(name):
            self.issues.append((source.number, f"Invalid parameter name {name}"))
        entry = entry_type(name)
        assert not isinstance(entry, DcmParameter)
        entry.line = source.number
        entry.x_dimension = int(width)
        data = self._data_lines(entry, source)
        if isinstance(entry, DcmParameterBlock):
            entry.y_dimension = int(height[0]) if height[0] is not None else 1
            self._read_parameter_block(entry, data, height[0] is not None)
            if height[0] is not None and entry.y_dimension == 1 and not self.legacy:
                entry.values = entry.values.reshape(1, -1)
        elif isinstance(entry, DcmCharacteristicMap):
            entry.y_dimension = int(height[0])
            self._read_map(entry, data)
        else:
            self._read_line_or_distribution(entry, data)
        return entry

    def _data_lines(self, entry: DcmEntry, source: Source) -> Iterator[tuple[str, str]]:
        # The reader and writer share the entry's DCM field definitions.
        # pylint: disable=protected-access
        fields = {**entry._common_fields, **entry._unit_fields}
        mappings = entry._mapping_fields
        seen = set()
        for line in self._block_lines(source, entry.name):
            if line.startswith(_COMMENTS):
                comment = line[1:].strip()
                for field, attr in mappings.items():
                    match = re.fullmatch(rf"{field}\s+(.+)", comment)
                    if match:
                        if field in seen:
                            self.issues.append((source.number, f"{entry.name}: duplicate {field}"))
                        seen.add(field)
                        setattr(entry, attr, match.group(1))
                        break
                else:
                    entry.comment = (entry.comment or "") + comment + "\n"
                continue
            field = line.split(maxsplit=1)[0]
            if field in fields or (isinstance(entry, DcmParameter) and field in ("TEXT", "WERT")):
                if field in seen and not (field == "TEXT" and isinstance(entry, TextString)):
                    self.issues.append((source.number, f"{entry.name}: duplicate {field}"))
                seen.add(field)
            if field in fields:
                setattr(entry, fields[field], self.parse_string(line))
            elif field == "VAR":
                variant = self.parse_variant(line)
                if entry.variants.keys() & variant.keys():
                    self.issues.append((source.number, f"{entry.name}: duplicate variant"))
                entry.variants.update(variant)
            else:
                yield field, line

    def _read_parameter(self, entry: DcmParameter, lines: Iterable[tuple[str, str]]) -> None:
        for field, line in lines:
            if field == "WERT":
                entry.value = self.convert_value(line.split(maxsplit=1)[1])
            elif field == "TEXT":
                entry.text = ((entry.text or "") if isinstance(entry, TextString) else "") + self.parse_string(line)
            else:
                entry.extra_lines.append(line)
                self.logger.warning("Unknown parameter field: %s", line)

    def _read_parameter_block(self, entry: DcmParameterBlock, lines: Iterable[tuple[str, str]], matrix=False) -> None:
        rows: list[list] = []
        for field, line in lines:
            if field in ("WERT", "TEXT"):
                row = self.parse_block_parameters(line)
                rows.append(row)
                if entry.y_dimension != 1 and len(row) != entry.x_dimension:
                    self.logger.error("X dimension in %s do not match description!", entry.name)
            else:
                entry.extra_lines.append(line)
                self.logger.warning("Unknown parameter field: %s", line)
        if matrix and len(rows) != entry.y_dimension:
            self.issues.append((entry.line, f"{entry.name}: invalid matrix row count"))
        if entry.y_dimension == 1:
            values = list(chain.from_iterable(rows))
            if len(values) != entry.x_dimension:
                self.logger.error("X dimension in %s do not match description!", entry.name)
            entry.values = _as_vector(values)
        else:
            if len(rows) != entry.y_dimension:
                self.logger.error("Y dimension in %s do not match description!", entry.name)
            entry.values = _as_matrix(rows)

    def _read_line_or_distribution(
        self, entry: DcmCharacteristicLine | DcmDistribution, lines: Iterable[tuple[str, str]]
    ) -> None:
        x_axis = []
        values: list[int | float | str] = []
        for field, line in lines:
            if field == "ST/X":
                if values:
                    self.issues.append((entry.line, f"{entry.name}: ST/X after WERT"))
                x_axis.extend(self.parse_block_parameters(line))
            elif field == "WERT" and isinstance(entry, DcmCharacteristicLine):
                values.extend(self.parse_block_parameters(line))
            else:
                entry.extra_lines.append(line)
                self.logger.warning("Unknown parameter field: %s", line)
        if len(x_axis) != entry.x_dimension:
            self.logger.error("X dimension in %s do not match description!", entry.name)
        entry.coords = (_as_vector(x_axis),)
        if isinstance(entry, DcmCharacteristicLine):
            if len(values) != entry.x_dimension:
                self.logger.error("Values dimension in %s does not match description!", entry.name)
            entry.values = _as_vector(values)

    def _read_map(self, entry: DcmCharacteristicMap, lines: Iterable[tuple[str, str]]) -> None:
        x_axis = []
        y_axis: list[int | float] = []
        rows: list[list] = []
        for field, line in lines:
            if field == "ST/X":
                if y_axis:
                    self.issues.append((entry.line, f"{entry.name}: ST/X after ST/Y"))
                x_axis.extend(self.parse_block_parameters(line))
            elif field == "ST/Y":
                if not x_axis:
                    self.issues.append((entry.line, f"{entry.name}: ST/Y before ST/X"))
                y_axis.append(self.convert_value(line.split(maxsplit=1)[1]))
                rows.append([])
            elif field == "WERT":
                if not rows:
                    raise ValueError(f"Values before stx/sty in {entry.name}")
                rows[-1].extend(self.parse_block_parameters(line))
            else:
                entry.extra_lines.append(line)
                self.logger.warning("Unknown parameter field: %s", line)
        if len(y_axis) != entry.y_dimension:
            self.logger.error("Y dimension in %s does not match description!", entry.name)
        if len(x_axis) != entry.x_dimension:
            self.logger.error("X dimension in %s do not match description!", entry.name)
        for row in rows:
            if len(row) != entry.x_dimension:
                self.logger.error("Values dimension in %s does not match description!", entry.name)
        entry.coords = (_as_vector(y_axis), _as_vector(x_axis))
        entry.values = _as_matrix(rows)
