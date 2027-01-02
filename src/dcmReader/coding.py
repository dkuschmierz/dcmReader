"""DCM 2.0 variant tokens and module headers."""

import re

from .models.entry import _number, _quote

IDENTIFIER = r"[A-Za-z_][A-Za-z0-9_]*"
COMPONENT = rf"{IDENTIFIER}(?:\[[0-9]+\])*"
NAME = re.compile(rf"{COMPONENT}(?:\.{COMPONENT})*")
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
QUOTED = r'"((?:[^"\\]|\\.)*)"'
_TOKEN = rf'(?:{QUOTED}|([^\s"=]+))(?=\s|$)'
_VALUE = re.compile(_TOKEN)
_ASSIGNMENT = re.compile(rf"({IDENTIFIER})\s*=\s*{_TOKEN}")
MODULE = re.compile(rf"MODULKOPF\s+(?:({IDENTIFIER})\s+)?{QUOTED}")


def tokens(text, parser, *, assignments=False):
    pattern = _ASSIGNMENT if assignments else _VALUE
    pos = 0
    while pos < len(text):
        match = pattern.match(text, pos)
        if not match:
            raise ValueError(f"Invalid variant token: {text[pos:]}")
        quoted, bare = match.groups()[-2:]
        if quoted is not None:
            value = parser.decode(quoted)
        elif NUMBER.fullmatch(bare):
            value = parser.convert_value(bare)
        elif re.fullmatch(IDENTIFIER, bare):
            value = bare
        else:
            raise ValueError(f"Invalid variant value: {bare}")
        yield (match[1], value) if assignments else value
        pos = match.end()
        while pos < len(text) and text[pos].isspace():
            pos += 1


def format_variant(value):
    if isinstance(value, str):
        return value if re.fullmatch(IDENTIFIER, value) else _quote(value)
    return _number(value)


def metadata(doc):
    records = {}
    if doc.variant_criteria:
        lines = ["VARIANTENKODIERUNG"]
        for name, values in doc.variant_criteria.items():
            lines.append(f"  KRITERIUM {name} " + " ".join(map(format_variant, values)))
        records["criteria"] = "\n".join([*lines, "END", ""])
    for name, parts in doc.module_headers.items():
        if isinstance(parts, str) or not parts:
            raise ValueError(f"Expected a list of module header lines for {name}")
        records["module " + name] = "".join(
            f"MODULKOPF {name + ' ' if i == 0 else ''}{_quote(part)}\n" for i, part in enumerate(parts)
        )
    return records
