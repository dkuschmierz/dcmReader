"""Preserve original blocks where possible or normalize and sort them."""

from io import StringIO
from pathlib import Path
from tempfile import NamedTemporaryFile

from .coding import metadata
from .document import DcmDocument
from .exceptions import DcmSerializationError
from .parser import _COMMENTS


def functions(entries, comments=""):
    return "FUNKTIONEN\n" + comments + "".join(f"  {e}\n" for e in entries) + "END\n"


def _edited_functions(record, group, raw, added):
    # Replay the original block so comments and blank lines keep their positions.
    entries = iter(record)
    retained = set(group)
    for line in raw.splitlines(keepends=True):
        if line.split(maxsplit=1)[:1] == ["FKT"]:
            entry = next(entries)
            if entry in retained:
                yield f"  {entry}\n"
        else:
            if line.strip() == "END":
                yield from (f"  {entry}\n" for entry in added)
            yield line


def render(record, version):
    if record == "version":
        return f"KONSERVIERUNG_FORMAT {version}\n"
    if isinstance(record, tuple):
        return functions(record)
    return f"{record}\n"


class DcmWriter:
    def chunks(self, doc, mode):
        if mode not in ("canonical", "preserve"):
            raise ValueError(f"Unknown mode {mode}")
        headers = metadata(doc)
        if mode == "preserve" and doc.layout:
            added = [value for key, value in headers.items() if key not in doc.original]
            entries = set(doc)
            existing = {f for record, _ in doc.layout if isinstance(record, tuple) for f in record}
            added_functions = [f for f in doc.functions if f not in existing]
            if not any(isinstance(record, tuple) for record, _ in doc.layout) and added_functions:
                added.insert(0, functions(added_functions))
                added_functions = []
            remaining = set(doc.functions) & existing
            last = ""
            for record, raw in doc.layout:
                if record is None:
                    last = raw
                else:
                    if isinstance(record, str) and record != "version":
                        if record not in headers:
                            continue
                        current = headers[record]
                    elif isinstance(record, tuple):
                        group = tuple(f for f in record if f in remaining)
                        remaining.difference_update(group)
                        current = functions((*group, *added_functions))
                        if current != doc.original.get(record):
                            current = "".join(_edited_functions(record, group, raw, added_functions))
                        added_functions = []
                    elif record == "version":
                        current = render(record, doc.version)
                    elif record in entries:
                        entries.remove(record)
                        current = render(record, doc.version)
                    else:
                        continue
                    last = raw if current == doc.original.get(record) else current
                yield last
                if record == "version" and added:
                    if not last.endswith("\n"):
                        yield "\n"
                    yield from added
            if entries and not last.endswith("\n"):
                yield "\n"
            for entry in doc:
                if entry in entries:
                    yield f"{entry}\n"
            return
        before = True
        for record, raw in doc.layout:
            if record == "version":
                before = False
                break
            if record is None:
                yield raw
        yield render("version", doc.version)
        comments = "".join(
            line + "\n"
            for record, raw in doc.layout
            if isinstance(record, tuple)
            for line in raw.splitlines()
            if line.lstrip().startswith(_COMMENTS)
        )
        if len(doc.functions) or comments:
            yield functions(sorted(doc.functions) if mode == "canonical" else doc.functions, comments)
        yield from headers.values()
        if not before:
            after = False
            for record, raw in doc.layout:
                if record == "version":
                    after = True
                if after and record is None and raw.strip():
                    yield raw.rstrip("\r\n") + "\n"
        for e in sorted(doc, key=lambda e: e.sort_key()) if mode == "canonical" else doc:
            yield f"\n{e}\n"

    def write(self, doc, stream, mode):
        try:
            stream.writelines(self.chunks(doc, mode))
        except (ValueError, TypeError, IndexError) as err:
            raise DcmSerializationError(str(err)) from err


def dump(doc, file, *, mode="preserve", encoding="utf-8"):
    if not isinstance(doc, DcmDocument):
        doc = DcmDocument(doc)
    writer = DcmWriter()
    if hasattr(file, "write"):
        writer.write(doc, file, mode)
        return
    path = Path(file)
    with NamedTemporaryFile(mode="w", dir=path.parent, encoding=encoding, newline="", delete=False) as stream:
        tmp = Path(stream.name)
        try:
            writer.write(doc, stream, mode)
            stream.close()
            if path.exists():
                tmp.chmod(path.stat().st_mode)
            tmp.replace(path)
        finally:
            stream.close()
            tmp.unlink(missing_ok=True)


def dumps(doc, *, mode="preserve"):
    out = StringIO()
    dump(doc, out, mode=mode)
    return out.getvalue()
