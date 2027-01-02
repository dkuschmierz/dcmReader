"""Ordered documents with explicit handling of duplicate names."""

from copy import deepcopy
from fnmatch import fnmatchcase

from .comparison import compare
from .exceptions import DcmDuplicateNameError
from .parser import (
    DcmCharacteristicLine,
    DcmCharacteristicMap,
    DcmDistribution,
    DcmEntry,
    DcmFunction,
    DcmParameter,
    DcmParameterBlock,
)
from .validation import validate


class Entries:
    def __init__(self, entries=()):
        self._ordered = []
        self._generation = DcmEntry.rename_generation
        self._names = {}
        for entry in entries:
            self.add(entry)

    @property
    def _index(self):
        if self._generation != DcmEntry.rename_generation:
            self._names = {}
            for e in self._ordered:
                self._names.setdefault(e.name, []).append(e)
            self._generation = DcmEntry.rename_generation
        return self._names

    def add(self, entry):
        if not isinstance(entry, DcmEntry):
            raise TypeError("Expected DcmEntry")
        self._index.setdefault(entry.name, []).append(entry)
        self._ordered.append(entry)
        return entry

    def __iter__(self):
        return iter(self._ordered)

    def __len__(self):
        return len(self._ordered)

    def __contains__(self, name):
        return name in self._index

    def keys(self):
        return self._index.keys()

    def items(self):
        return ((e.name, e) for e in self)

    def get_all(self, name):
        return list(self._index.get(name, ()))

    def __getitem__(self, name):
        matches = self._index[name]
        if len(matches) > 1:
            raise DcmDuplicateNameError(f"Ambiguous name: {name}. Use get_all()")
        return matches[0]

    def get(self, name, default=None):
        return self[name] if name in self else default

    def find(self, pattern):
        return Entries(e for e in self if fnmatchcase(e.name, pattern))

    def filter(self, **criteria):
        return Entries(e for e in self if all(getattr(e, k, None) == v for k, v in criteria.items()))


class DcmDocument(Entries):
    validate = validate
    compare = compare

    def __init__(self, entries=()):
        self._groups = {}
        self.functions = Entries()
        self.version = "2.0"
        self.source = "<memory>"
        self.variant_criteria = {}
        self.module_headers = {}
        self.layout = []
        self.issues = []
        self.original = {}
        super().__init__(entries)

    def add(self, entry):
        if isinstance(entry, DcmFunction):
            return self.functions.add(entry)
        self._groups.clear()
        return super().add(entry)

    def retain(self, predicate):
        """Keep selected entries and their source layout after full-file validation."""
        removed = {entry for entry in self if not predicate(entry)}
        self.layout = [(record, raw) for record, raw in self.layout if record not in removed]
        for entry in removed:
            self.original.pop(entry, None)
        entries = [e for e in self if e not in removed]
        self._groups.clear()
        super().__init__(entries)

    def _group(self, kind):
        if kind not in self._groups:
            self._groups[kind] = Entries(e for e in self if isinstance(e, kind))
        return self._groups[kind]

    @property
    def parameters(self):
        return self._group(DcmParameter)

    @property
    def blocks(self):
        return self._group(DcmParameterBlock)

    @property
    def curves(self):
        return self._group(DcmCharacteristicLine)

    @property
    def maps(self):
        return self._group(DcmCharacteristicMap)

    @property
    def distributions(self):
        return self._group(DcmDistribution)

    def write(self, file, **kwargs):
        from .writer import dump

        dump(self, file, **kwargs)

    def __eq__(self, other):
        if not isinstance(other, DcmDocument):
            return NotImplemented
        if self.variant_criteria != other.variant_criteria or self.module_headers != other.module_headers:
            return False
        if self.version != other.version:
            return False
        if any(len(group) != len(group.keys()) for group in (self, other, self.functions, other.functions)):
            from .comparison import changes

            return all(
                len(a) == len(b)
                and all(x.name == y.name and not changes(x, y, 0, 0) for x, y in zip(a, b, strict=True))
                for a, b in ((self, other), (self.functions, other.functions))
            )
        diff = self.compare(other)
        return not (diff.modified or diff.added or diff.removed)

    def merge(self, other, conflict="raise"):
        if conflict not in ("raise", "replace", "keep"):
            raise ValueError("Invalid conflict policy")
        result = deepcopy(self)
        for field in ("variant_criteria", "module_headers"):
            target = getattr(result, field)
            for name, value in getattr(other, field).items():
                if name in target and target[name] != value and conflict == "raise":
                    raise DcmDuplicateNameError(name)
                if name not in target or conflict == "replace":
                    target[name] = deepcopy(value)
        for target, source in ((result, other), (result.functions, other.functions)):
            for name in source.keys():
                entry = source[name]
                if name not in target:
                    target.add(deepcopy(entry))
                elif conflict == "raise":
                    raise DcmDuplicateNameError(name)
                elif conflict == "replace":
                    old = target[name]
                    replacement = deepcopy(entry)
                    target._ordered[target._ordered.index(old)] = replacement
                    target._index[name] = [replacement]
        result._groups.clear()
        return result
