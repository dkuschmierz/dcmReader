"""Definition of a DCM fixed characteristic map."""

from dcmReader.dcm_characteristic_map import DcmCharacteristicMap


class DcmFixedCharacteristicMap(DcmCharacteristicMap):
    """A characteristic map written with the FESTKENNFELD keyword."""

    _type_name = "FESTKENNFELD"
