"""Semantic comparisons without coercing large integers to floating point."""

from dataclasses import dataclass, field
from numbers import Real

import numpy as np


def _delta(a, b):
    # Subtract the integral part exactly before accounting for any fraction.
    if isinstance(a, float) and isinstance(b, int):
        a, b = b, a
    if isinstance(a, int) and isinstance(b, float) and np.isfinite(b):
        whole = int(b)
        if b == whole:
            return abs(a - whole)
        return abs((a - whole) - (b - whole))
    return abs(a - b)


def equal(a, b, rtol=0, atol=0):
    # Preserve mixed types and large integers when comparing Python sequences.
    if isinstance(a, (list, tuple)):
        a = np.asarray(a, dtype=object)
    if isinstance(b, (list, tuple)):
        b = np.asarray(b, dtype=object)
    if isinstance(a, np.ndarray) and a.ndim == 0:
        a = a.item()
    if isinstance(b, np.ndarray) and b.ndim == 0:
        b = b.item()
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        if not isinstance(a, np.ndarray) or not isinstance(b, np.ndarray) or a.shape != b.shape:
            return False
        if a.dtype == b.dtype and a.dtype.kind != "O":
            if np.array_equal(a, b):
                return True
            if not (rtol or atol):
                return False
        return all(equal(x, y, rtol, atol) for x, y in zip(a.flat, b.flat, strict=False))
    if isinstance(a, np.generic):
        a = a.item()
    if isinstance(b, np.generic):
        b = b.item()
    if a == b:
        return True
    if not (rtol or atol) or not isinstance(a, Real) or not isinstance(b, Real):
        return False
    return _delta(a, b) <= (atol + rtol * abs(b) if rtol else atol)


def changes(a, b, rtol, atol):
    if type(a) is not type(b):
        return {"type"}
    fields = set()
    if a.shape != b.shape:
        fields.add("shape")
    if len(a.coords) != len(b.coords) or any(not equal(x, y) for x, y in zip(a.coords, b.coords, strict=False)):
        fields.add("coordinates")
    for key in a.attrs.keys() | b.attrs.keys():
        if a.attrs.get(key) != b.attrs.get(key):
            fields.add(key)
    if a.extra_lines != b.extra_lines:
        fields.add("extra_lines")
    if not equal(a.values, b.values, rtol, atol):
        fields.add("values")
    return fields


@dataclass
class Difference:
    added: dict = field(default_factory=dict)
    removed: dict = field(default_factory=dict)
    modified: dict = field(default_factory=dict)
    unchanged: dict = field(default_factory=dict)

    details: dict = field(default_factory=dict)

    def summary(self):
        lines = [f"{key.title()}: {len(group)}" for key, group in vars(self).items() if key != "details"]
        for key, fields in self.modified.items():
            lines.append(f"{key}: {', '.join(sorted(fields))}")
            if key in self.details:
                lines.append(f"  {self.details[key]}")
        return "\n".join(lines)


def compare(old, new, rtol=0, atol=0):
    if min(rtol, atol) < 0:
        raise ValueError("Negative tolerance")
    result = Difference()
    for prefix, field_name in (("KRITERIUM ", "variant_criteria"), ("MODULKOPF ", "module_headers")):
        left, right = getattr(old, field_name), getattr(new, field_name)
        for name in sorted(left.keys() | right.keys()):
            key = prefix + name
            if name not in left:
                result.added[key] = right[name]
            elif name not in right:
                result.removed[key] = left[name]
            elif left[name] != right[name]:
                result.modified[key] = {field_name}
            else:
                result.unchanged[key] = left[name]
    for prefix, left, right in (("", old, new), ("FKT ", old.functions, new.functions)):
        for name in sorted(set(left.keys()) | set(right.keys())):
            key = prefix + name
            if name not in left:
                result.added[key] = right[name]
            elif name not in right:
                result.removed[key] = left[name]
            else:
                fields = changes(left[name], right[name], rtol, atol)
                if fields:
                    result.modified[key] = fields
                    if "values" in fields and not fields.intersection({"shape", "coordinates"}):
                        a, b = left[name], right[name]
                        if a.ndim == 0:
                            result.details[key] = f"Previous: {a.values.item()!r}, current: {b.values.item()!r}"
                        elif a.dtype.kind in "iuf" and b.dtype.kind in "iuf":
                            count = 0
                            maximum = 0
                            for x, y in zip(a.values.flat, b.values.flat, strict=True):
                                if not equal(x, y, rtol, atol):
                                    count += 1
                                    maximum = max(maximum, _delta(x.item(), y.item()))
                            unit = getattr(b, "unit", None) or ""
                            result.details[key] = (
                                f"Changed cells: {count}/{a.size}, maximum delta: {maximum} {unit}".strip()
                            )
                else:
                    result.unchanged[key] = left[name]
    return result
