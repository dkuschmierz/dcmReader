"""Definition of a DCM group characteristic map."""

from dcmReader.models.map import DcmCharacteristicMap


class DcmGroupCharacteristicMap(DcmCharacteristicMap):
    """A characteristic map written with the GRUPPENKENNFELD keyword."""

    _type_name = "GRUPPENKENNFELD"
