"""NumPy-native automotive calibration data."""

from dcmReader.models.block import DcmParameterBlock as Block
from dcmReader.models.curve import DcmCharacteristicLine as Curve
from dcmReader.models.distribution import DcmDistribution as Distribution
from dcmReader.models.entry import DcmEntry
from dcmReader.models.function import DcmFunction as Function
from dcmReader.models.map import DcmCharacteristicMap as Map
from dcmReader.models.parameter import DcmParameter as Parameter
from dcmReader.models.parameter import TextString

from .dcm_reader import DcmReader
from .document import DcmDocument
from .exceptions import (
    DcmDimensionError,
    DcmDuplicateNameError,
    DcmError,
    DcmParseError,
    DcmSerializationError,
    DcmUnsupportedFormatError,
    DcmValidationError,
)
from .io import iter_entries, load, loads
from .models.fixed_characteristic_line import DcmFixedCharacteristicLine as FixedCurve
from .models.fixed_characteristic_map import DcmFixedCharacteristicMap as FixedMap
from .models.group_characteristic_line import DcmGroupCharacteristicLine as GroupCurve
from .models.group_characteristic_map import DcmGroupCharacteristicMap as GroupMap
from .parser import DcmParser
from .validation import DcmValidator, Issue
from .writer import DcmWriter, dump, dumps

__all__ = [
    "DcmParser",
    "DcmWriter",
    "DcmValidator",
    "Issue",
    "FixedMap",
    "FixedCurve",
    "GroupMap",
    "GroupCurve",
    "load",
    "loads",
    "dump",
    "dumps",
    "iter_entries",
    "DcmReader",
    "DcmDocument",
    "DcmEntry",
    "Parameter",
    "Block",
    "Curve",
    "Map",
    "Distribution",
    "Function",
    "TextString",
    "DcmError",
    "DcmParseError",
    "DcmValidationError",
    "DcmDimensionError",
    "DcmDuplicateNameError",
    "DcmSerializationError",
    "DcmUnsupportedFormatError",
]
