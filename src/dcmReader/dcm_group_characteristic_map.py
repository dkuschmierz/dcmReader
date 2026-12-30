"""Definition of a DCM group characteristic map."""

from dcmReader.dcm_characteristic_map import DcmCharacteristicMap


class DcmGroupCharacteristicMap(DcmCharacteristicMap):
    """A characteristic map written with the GRUPPENKENNFELD keyword."""

    _type_name = "GRUPPENKENNFELD"
