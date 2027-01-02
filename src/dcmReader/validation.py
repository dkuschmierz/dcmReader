"""Structural checks shared by the reader and editor."""

import re
from collections import Counter
from dataclasses import dataclass

import numpy as np

from . import specification
from .coding import IDENTIFIER
from .exceptions import DcmDimensionError, DcmDuplicateNameError, DcmValidationError
from .parser import DcmDistribution, DcmParameter, DcmParameterBlock, TextString


@dataclass(frozen=True)
class Issue:
    source: str
    line: int
    message: str
    error: type[DcmValidationError] = DcmValidationError

    def __str__(self):
        return f"{self.source}:{self.line}: {self.message}"


def _has_nonfinite(value):
    if isinstance(value, np.ndarray):
        if value.dtype.kind == "f":
            return not np.isfinite(value).all()
        return value.dtype.kind == "O" and any(_has_nonfinite(item) for item in value.flat)
    if isinstance(value, (list, tuple)):
        return any(_has_nonfinite(item) for item in value)
    return isinstance(value, (float, np.floating)) and not np.isfinite(value)


def validate(doc, raise_on_error=False, *, spec=False):
    issues = [Issue(doc.source, *item) for item in doc.issues]
    if spec:
        issues.extend(Issue(doc.source, *item) for item in specification.check_layout(doc))
        if doc.version != "2.0":
            issues.append(Issue(doc.source, 0, "Expected DCM 2.0"))
    for name, parts in doc.module_headers.items():
        if not re.fullmatch(IDENTIFIER, name) or not parts or isinstance(parts, str):
            issues.append(Issue(doc.source, 0, f"Invalid module header {name}"))
    for name, values in doc.variant_criteria.items():
        if not re.fullmatch(IDENTIFIER, name) or not values or len(set(values)) != len(values):
            issues.append(Issue(doc.source, 0, f"Invalid criterion {name}"))
    for f in doc.functions:
        if not re.fullmatch(IDENTIFIER, f.name):
            issues.append(Issue(doc.source, f.line, f"Invalid function name {f.name}"))
        if spec and (f.version is None or f.description is None):
            issues.append(Issue(doc.source, f.line, f"Incomplete FKT {f.name}"))
    for group in (doc, doc.functions):
        for name, count in Counter(e.name for e in group).items():
            if count > 1:
                issues.append(Issue(doc.source, 0, f"Ambiguous name: {name}", DcmDuplicateNameError))
    for e in doc:

        def report(message, error=DcmValidationError, entry=e):
            issues.append(Issue(doc.source, entry.line, f"{entry.name}: {message}", error))

        if spec:
            for message in specification.check_entry(e, doc):
                report(message)
        if spec or doc.variant_criteria:
            for name, value in e.variants.items():
                if name not in doc.variant_criteria:
                    report(f"Unknown criterion {name}")
                elif value not in doc.variant_criteria[name]:
                    report(f"Invalid value for criterion {name}")
        if not e.name.strip() or "\n" in e.name or "\r" in e.name:
            report("Missing name")
        if e.function and e.function not in doc.functions:
            report(f"Unknown function {e.function}")
        for line in e.extra_lines:
            report(f"Unsupported field {line}")
        for arr in (*e.coords, e.values):
            if _has_nonfinite(arr):
                report("Non-finite number")
        if any(a.ndim != 1 for a in e.coords):
            report("Coordinates must be one-dimensional", DcmDimensionError)
        if isinstance(e, DcmParameter):
            if e.value is not None and e.text is not None:
                report("WERT and TEXT are mutually exclusive")
            if e.shape != ():
                report("Missing or invalid scalar payload")
            if isinstance(e, TextString) and (e.text is None or e.value is not None):
                report("Expected TEXT")
            continue
        if isinstance(e, DcmParameterBlock):
            expected = e.shape
            if e.ndim == 1 and any(isinstance(v, np.ndarray) for v in e.values):
                report("Unequal matrix rows", DcmDimensionError)
            if e.ndim not in (1, 2):
                report("Expected vector or matrix", DcmDimensionError)
        else:
            expected = tuple(len(a) for a in e.coords)
            if not isinstance(e, DcmDistribution) and expected != e.shape:
                report(f"Expected shape {expected}, found {e.shape}", DcmDimensionError)
        for key, n in zip(("x_dimension", "y_dimension"), reversed(expected), strict=False):
            declared = getattr(e, key, None)
            if declared is not None and declared != n:
                report(f"{key}: expected {declared}, found {n}", DcmDimensionError)
        if isinstance(e, DcmParameterBlock) and e.y_dimension not in (None, 1) and e.ndim != 2:
            report("Expected matrix", DcmDimensionError)
    if issues and raise_on_error:
        raise issues[0].error("\n".join(map(str, issues)))
    return issues


class DcmValidator:
    """Check a DCM document independently of the parser."""

    validate = staticmethod(validate)
