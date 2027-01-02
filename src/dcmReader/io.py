"""File, stream and string entry points."""

from contextlib import nullcontext
from fnmatch import fnmatchcase
from io import StringIO

from .coding import metadata
from .document import DcmDocument
from .exceptions import DcmUnsupportedFormatError
from .parser import DcmParser, logger
from .writer import render


def _open(file, encoding):
    return nullcontext(file) if hasattr(file, "read") else open(file, encoding=encoding, newline="")


def _selected(entry, include):
    if isinstance(include, str):
        include = [include]
    return include is None or any(fnmatchcase(entry.name, pattern) for pattern in include)


def load(file, *, encoding="utf-8", strict=False, include=None, legacy=False, log=logger):
    """Load a path or text stream. Optionally select names using shell patterns."""
    if strict not in (False, True, "spec"):
        raise ValueError("strict must be False, True or 'spec'")
    parser = DcmParser(legacy, log)
    with _open(file, encoding) as stream:
        doc = DcmDocument(parser.parse(stream, select=None if strict == "spec" else lambda e: _selected(e, include)))
        doc.source = str(getattr(stream, "name", "<string>"))
    doc.variant_criteria = parser.variant_criteria
    doc.module_headers = parser.module_headers
    doc.original.update(metadata(doc))
    doc.version = parser.version
    doc.issues = parser.issues
    if doc.version != "2.0":
        if strict:
            raise DcmUnsupportedFormatError(f"{doc.source}: unsupported version {doc.version}")
        doc.issues.append((0, f"Unsupported version {doc.version}"))
    for f in parser._functions_list:
        doc.add(f)
    for record, raw in parser.layout:
        doc.layout.append((record, raw))
        if record is not None and record not in doc.original:
            doc.original[record] = render(record, doc.version)
    if strict:
        doc.validate(raise_on_error=True, spec=strict == "spec")
        if strict == "spec" and include is not None:
            doc.retain(lambda entry: _selected(entry, include))
    return doc


def loads(text, **kwargs):
    """Parse DCM text using the same options as load."""
    return load(StringIO(text), **kwargs)


def iter_entries(file, *, encoding="utf-8", include=None):
    """Stream entries without retaining the document and its source layout."""
    with _open(file, encoding) as stream:
        for entry in DcmParser().parse(stream, capture=False):
            if _selected(entry, include):
                yield entry
