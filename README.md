# dcmReader

Read, edit, compare and write automotive DCM calibration files using NumPy.
The supported format is `KONSERVIERUNG_FORMAT 2.0`. Requires Python 3.10+ and NumPy 1.23+.

## Quick start

From a checkout, run `python -m pip install .`. The examples use the included sample file.

```python
import dcmReader as dcm

baseline = dcm.load("tests/Sample.dcm", strict=True)
cal = dcm.load("tests/Sample.dcm")
cal["valueParameter"].value = 30
table = cal.maps["characteristicMap"]
print(table.dims, table.shape, table.unit)
print(table.x[0], table.y[0], table.values[0, 0])
table.values = table.values * 1.05

print(baseline.compare(cal).summary())
cal.validate(raise_on_error=True)
cal.write("modified.dcm")
```

## Documents and entries

`load(path_or_text_stream)` and `loads(text)` create a new document.
`dump(document, path_or_text_stream)` and `dumps(document)` serialize a document or iterable of entries.
The path API uses UTF-8 by default and accepts `encoding="cp1252"` for legacy files.
Streams stay open. File writes use a temporary file in the destination directory and replace the target after successful serialization.

```python
from dcmReader import DcmDocument, Parameter, Curve, Map, Function

doc = DcmDocument()
doc.add(Function("Control", "1.0", "Engine control"))
doc.add(Parameter("IdleSpeed", value=800, unit="rpm", function="Control"))
doc.add(Curve("TorqueLimit", x=[1000, 2000, 3000], values=[100, 150, 200],
              unit_x="rpm", unit="Nm"))
doc.add(Map("Fuel", x=[1000, 2000], y=[0.5, 1.0], values=[[5, 6], [8, 10]]))
print(doc["TorqueLimit"].interpolate(2500))  # 175.0
doc.write("generated.dcm", mode="canonical")
```

| Collection | Constructors | Data |
|---|---|---|
| `parameters` | `Parameter`, `TextString` | Scalar `.value` or `.text` |
| `blocks` | `Block` | Vector or matrix of numbers or strings |
| `curves` | `Curve`, `FixedCurve`, `GroupCurve` | X coordinates and values |
| `maps` | `Map`, `FixedMap`, `GroupMap` | Rows indexed by Y and columns by X |
| `distributions` | `Distribution` | X coordinates and empty values |
| `functions` | `Function` | Function declarations in a separate namespace |

Iterating a document yields calibration entries in source order. Use `doc.functions` for declarations.
Lookups support `in`, `len`, `get`, `keys`, `items`, `find("Torque*")` and `filter(unit="rpm")`.
Use `doc.add(entry)` to insert entries. Group and search results share the original entry objects.
Duplicate names are retained. A single-name lookup raises `DcmDuplicateNameError` on ambiguity.
Use `doc.get_all(name)` and inspect `.variants` before selecting an entry.

Every entry has `.values`, `.coords`, `.attrs`, `.dims`, `.dtype`, `.shape`, `.size` and `.ndim`.
NumPy indexing is positional. Duplicate coordinates survive parsing.
Indexed assignments to numeric arrays created by the reader reject lossy conversions before changing any cells.
For example, assigning `1.9` to an integer array raises `ValueError`. To allow fractions, first use
`entry.values = entry.values.astype(float)` if all existing integers fit exactly in a float, or use
`entry.values = entry.values.astype(object)` for mixed precision. Writes through plain NumPy views
such as `np.asarray(entry.values)` or functions such as `np.copyto` bypass this check.

Integer arrays and slices check `+=`, `-=` and `*=` with integer operands for overflow before writing.
For a single cell, use `values[i] = int(values[i]) + 1` to do the arithmetic in Python. NumPy scalar
arithmetic such as `values[i] += 1` and separate expressions such as `values + 1` can overflow before assignment.

Dimensions are inferred at construction. When resizing arrays, update the corresponding coordinates and
declared `x_dimension` or `y_dimension` before validation.
Scalar arrays have shape `()`. A block with explicit `@ 1` has shape `(1, nx)` in the document API.

For large inputs, `dcm.iter_entries(path, include=["Torque*", "Fuel*"])` yields entries as they are parsed.
`dcm.load(path, include="Torque*")` retains only selected entries plus functions and document metadata.
Both inspect input sequentially. Writing a filtered document exports only that selection.

## ETAS DCM 2.0

Use `strict="spec"` to check the grammar in ETAS *DCM File Formats*, QS010002 R03 EN,
section 3.2. The CLI equivalent is `dcmreader validate calibration.dcm --spec`.

```python
import dcmReader as dcm

doc = dcm.load("calibration.dcm", strict="spec")
doc.module_headers["Project"] = ["Engine calibration", "Release 2"]
doc.variant_criteria["Market"] = ["EU", "US"]
doc.variant_criteria["Fuel"] = [1, 2]
doc["IdleSpeed"].variants.update(Market="EU", Fuel=1)
doc.validate(spec=True, raise_on_error=True)
doc.write("edited.dcm", mode="canonical")
```

Each module header stores its first text and continuation lines as a list of strings.
Each criterion stores its allowed values. A single `VAR` line can assign several criteria.
Quoted numeric values stay strings. Both writing modes support these fields, as do
document comparison and merge.

The specification profile checks the field order, required `LANGNAME` and unit lines
(empty quoted strings are valid), function declarations, identifier syntax, variant membership,
and one physical line per list or matrix row. Group curves and maps require `*SSTX`
and, for maps, `*SSTY`. The named distributions must exist with matching dimensions.
For ASCET references such as `Axis\Module`, lookup uses the local name `Axis`.
With `include=`, this profile validates the whole source before filtering. Keep referenced
distributions in the selection when exporting a self-contained file.

Use `strict=True` for compatibility with existing files that use extensions such as
`TEXTSTRING`, wrapped lists, omitted metadata, or standalone variant assignments.
The repository's `tests/Sample.dcm` demonstrates this compatibility profile.
Writing preserves extensions and does not automatically repair invalid input.

## Validation and fidelity

- Permissive reading retains inconsistent dimensions and ragged rows for inspection. Ragged matrices use an object array of row arrays. Call `doc.validate()` for issues with source, line and message.
- `strict=True` rejects unsupported versions, missing function references, duplicate names, repeated metadata fields, unknown fields and inconsistent dimensions. Syntax errors such as a missing END fail in either mode. Catch `dcm.DcmError` for DCM exceptions.
- Integer tokens and integral scientific notation retain integer precision. Fractional values use binary floating point. Non-finite numeric payloads are rejected.
- The default `mode="preserve"` retains original text for unchanged blocks, including comments, unknown lines and ordering. Edited blocks are regenerated. Formatting and placement of extra fields within them may change. New entries are appended. Use the same encoding when writing.
- `mode="canonical"` normalizes blocks and sorts entries by function, description and name. Top-level comments and unsupported lines may move. Use preservation mode for vendor extensions. Review diagnostics before overwriting an original file.

## Compare and merge

```python
diff = baseline.compare(cal, rtol=1e-5, atol=1e-8)
print(diff.added, diff.removed, diff.modified, diff.unchanged)
print(diff.summary())
merged = baseline.merge(cal, conflict="replace")
```

Comparisons use names and include functions, metadata, variants, coordinates, shapes and payloads.
Tolerances apply to values. Coordinate changes suppress positional cell statistics.
Formatting and opaque top-level records are outside the comparison.
Merging returns an independent copy of the baseline with incoming entries and functions.
Conflicts raise by default. Choose `keep` or `replace` explicitly. Resolve ambiguous names before comparison or merging.

## Optional integrations

Install only the extras you need, for example
`python -m pip install ".[xarray,pandas,plot,excel,interpolation]"`.

| Extra | Example |
|---|---|
| xarray | `table.to_xarray().sel(x=2500, method="nearest")` |
| pandas | `table.to_dataframe().to_csv("map.csv")` |
| excel | `table.to_dataframe().to_excel("map.xlsx")` |
| plot | `table.plot()` |
| interpolation | `doc.maps["Fuel"].interpolate(x=1500, y=0.75)` |

Curve interpolation uses NumPy. Map interpolation uses SciPy.
Both require strictly increasing, finite axes with at least two points and reject extrapolation.
Use rectangular data for the array adapters.

## Command line

```sh
dcmreader info tests/Sample.dcm --json
dcmreader validate tests/Sample.dcm --strict
dcmreader list tests/Sample.dcm --type map
dcmreader show tests/Sample.dcm valueParameter
dcmreader diff tests/Sample.dcm modified.dcm
dcmreader sort tests/Sample.dcm -o sorted.dcm
dcmreader export tests/Sample.dcm --format csv
dcmreader export tests/Sample.dcm --format xlsx
```

Commands accept `--encoding`, `--strict` and `--json`. Exit status 0 indicates success,
1 indicates validation issues or differences, and 2 indicates a usage or operational error.
CSV exports one row per cell. Excel exports one sheet per entry.

## Migrating from DcmReader

```python
from dcmReader.dcm_reader import DcmReader

reader = DcmReader()
reader.read("tests/Sample.dcm")
print(reader.get_characteristic_maps()[0].values)
reader.write("sorted.dcm")
```

Legacy imports, list getters, successful append reads and sorted writes remain available.
Failed reads leave the previous document intact. Use `sort_entries=False` for source order.
The legacy API preserves literal escape sequences and flattens single-row blocks.
The new document API decodes escaped quotes and backslashes. It writes the exact supplied path.
Package configuration now lives in `pyproject.toml`. Earlier Python versions below 3.10 are no longer supported.

## Development

```sh
python -m pip install -e ".[dev,plot,excel,interpolation]"
python -m pytest --cov=dcmReader
ruff check src tests/api_test.py
mypy src
python -m build
twine check dist/*
```
