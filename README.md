# dcmReader
Parser for the DCM (Data Conservation format) format used by e.g. Vector, ETAS,...

## Basic usage
The read function of DcmParser parses the given DCM-file and stores internally the parsed values.

Sample program:
    from dcmReader.dcm_reader import DcmReader

    dcm = DcmReader()
    dcm.read("tests/Sample.dcm")

    readFunctions = dcm.get_functions()
    for fnc in readFunctions:
        print(fnc)

Will return:

    ParameterFunction
      Version: 1.0
      Description: Function for parameters
    BlockParameterFunction
      Version: 2.0
      Description: Function for block parameters
    CharacteristicLineFunction
      Version: 3.0
      Description: Function for characteristic line functions
    FixedCharacteristicLineFunction
      Version: 3.1
      Description: Function for fixed characteristic line functions
    GroupCharacteristicLineFunction
      Version: 3.2
      Description: Function for group characteristic line functions
    CharacteristicMapFunction
      Version: 4.0
      Description: Function for characteristic map functions
    FixedCharacteristicMapFunction
      Version: 4.1
      Description: Function for fixed characteristic map functions
    GroupCharacteristicMapFunction
      Version: 4.2
      Description: Function for group characteristic map functions
    DistributionFunction
      Version: 5.0
      Description: Function for distribution functions

You can also save a DCM object to a file with the write function. The output is sorted first by FUNKTION then by LANGNAME.
This can also be used to sort a DCM file:

    from dcmReader.dcm_reader import DcmReader

    dcm = DcmReader()
    dcm.read("tests/Sample.dcm")
    dcm.write("tests/Sample_sorted.dcm")

## NumPy data model

Each entry inherits from `DcmEntry` and exposes `.values` as a NumPy array,
`.shape` as its shape, `.coords` as a tuple of coordinate arrays, and `.attrs`
as a metadata dictionary. Named metadata such as `.description` and `.unit_x`
remains available where applicable.

```python
from dcmReader.dcm_reader import DcmReader

dcm = DcmReader()
dcm.read("tests/Sample.dcm")
table = dcm.get_characteristic_maps()[0]
y, x = table.coords
print(table.shape)          # (2, 6)
print(x[0], y[0])           # coordinates of the first cell
print(table.values[0, 0])   # WERT at that cell
print(table.attrs["unit_x"])
```

`.values` uses **positional** indexing. For a curve, use `curve.coords[0]`
for the X points and `curve.values[i]` for the value at position `i`. For a map,
rows correspond to Y and columns to X. Duplicate coordinates are preserved.

Scalar parameters have zero-dimensional arrays (`parameter.values.item()`);
their `.value` and `.text` properties are still available. A one-dimensional
parameter block has shape `(nx,)` even when its values span multiple lines.
A matrix block has shape `(ny, nx)`. Distributions store their support points
in `.coords[0]` and have empty `.values`; functions also have empty `.values`.

The reader logs discrepancies with declared dimensions and retains the data it
read. If matrix rows have unequal lengths, `.values` is a one-dimensional
object array containing the individual row arrays.

## UnitTests
The UnitTests can be run in the tests directory by running
    python Tests.py
