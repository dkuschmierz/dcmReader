"""Physical line checks for ETAS QS010002 R03, section 3.2."""

import re

from .coding import NAME, QUOTED
from .parser import (
    _COMMENTS,
    DcmCharacteristicMap,
    DcmDistribution,
    DcmGroupCharacteristicLine,
    DcmGroupCharacteristicMap,
    DcmParameter,
    DcmParameterBlock,
    TextString,
)

GROUPS = (DcmGroupCharacteristicLine, DcmGroupCharacteristicMap)


def check_layout(doc):
    for record, raw in doc.layout:
        if record is None or isinstance(record, str):
            continue
        if isinstance(record, tuple):
            if not record:
                yield 0, "Empty FUNKTIONEN"
            continue
        entry = record
        try:
            current = f"{entry}\n"
        except (ValueError, TypeError, IndexError) as err:
            yield entry.line, str(err)
            continue
        lines = (raw if current == doc.original.get(entry) else current).splitlines()
        fields = []
        for number, line in enumerate(lines[1:-1], entry.line + 1):
            line = line.strip()
            if not line:
                continue
            if line.startswith(_COMMENTS):
                if not isinstance(entry, GROUPS) or not line.startswith(("*SSTX ", "*SSTY ", "*SSTX\t", "*SSTY\t")):
                    continue
                line = line[1:]
            key, *rest = line.split(maxsplit=1)
            value = rest[0] if rest else ""
            if key in ("LANGNAME", "TEXT") or key in entry._unit_fields:
                if key != "TEXT" or isinstance(entry, DcmParameter):
                    if not re.fullmatch(QUOTED, value):
                        yield number, f"{entry.name}: expected quoted {key}"
            if key in ("DISPLAYNAME", "FUNKTION") and not NAME.fullmatch(value):
                yield number, f"{entry.name}: invalid {key}"
            fields.append(key)
        expected = ["LANGNAME"]
        expected.extend(k for k in ("DISPLAYNAME", "VAR", "FUNKTION") if k in fields)
        expected.extend(entry._unit_fields)
        if isinstance(entry, GROUPS):
            expected.extend(entry._mapping_fields)
        if isinstance(entry, DcmParameter):
            expected.append("TEXT" if entry.text is not None else "WERT")
            if lines[0].split(maxsplit=1)[1].startswith('"'):
                yield entry.line, f"{entry.name}: quoted parameter name"
        elif isinstance(entry, DcmParameterBlock):
            rows = len(entry.values) if entry.ndim == 2 else 1
            expected.extend(["TEXT" if "TEXT" in fields else "WERT"] * rows)
        else:
            expected.append("ST/X")
            if isinstance(entry, DcmCharacteristicMap):
                expected.extend(["ST/Y", "WERT"] * len(entry.coords[0]))
            elif not isinstance(entry, DcmDistribution):
                expected.append("WERT")
        if fields != expected:
            yield entry.line, f"{entry.name}: expected field sequence {' '.join(expected)}"


def check_entry(entry, doc):
    if any(not len(axis) for axis in entry.coords) or (isinstance(entry, DcmParameterBlock) and not entry.size):
        yield "Empty value or sample point list"
    if isinstance(entry, DcmParameterBlock) and entry.values.dtype.kind == "O":
        strings = [v for v in entry.values.flat if isinstance(v, str)]
        if strings and (len(strings) != entry.size or any(v not in ("true", "false") for v in strings)):
            yield "Expected a logical TEXT block"
    if isinstance(entry, TextString):
        yield "Use FESTWERT with TEXT"
    if not NAME.fullmatch(entry.name):
        yield "Invalid parameter name"
    if entry.description is None:
        yield "Missing LANGNAME"
    for field, attr in entry._unit_fields.items():
        if getattr(entry, attr) is None:
            yield f"Missing {field}"
    if entry.display_name is not None and not NAME.fullmatch(entry.display_name):
        yield "Invalid DISPLAYNAME"
    if isinstance(entry, GROUPS):
        for field, attr in entry._mapping_fields.items():
            reference = getattr(entry, attr)
            if not reference:
                yield f"Missing {field}"
                continue
            # ASCET appends a module path to the local distribution name.
            name = reference.split("\\", 1)[0]
            if any(not NAME.fullmatch(part) for part in reference.split("\\")):
                yield f"Invalid {field} reference {reference}"
                continue
            matches = doc.get_all(name)
            if len(matches) != 1 or not isinstance(matches[0], DcmDistribution):
                yield f"Invalid {field} distribution {reference}"
            elif len(matches[0].coords[0]) != len(entry.coords[-1 if field == "SSTX" else 0]):
                yield f"{field} distribution dimension mismatch"
