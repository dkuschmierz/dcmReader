"""Definition of a DCM fixed characteristic map."""

from dcmReader.models.map import DcmCharacteristicMap


class DcmFixedCharacteristicMap(DcmCharacteristicMap):
    """A characteristic map written with the FESTKENNFELD keyword."""

    _type_name = "FESTKENNFELD"
