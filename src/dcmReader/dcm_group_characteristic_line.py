"""Definition of a DCM group characteristic line."""

from dcmReader.dcm_characteristic_line import DcmCharacteristicLine


class DcmGroupCharacteristicLine(DcmCharacteristicLine):
    """A characteristic line written with the GRUPPENKENNLINIE keyword."""

    _type_name = "GRUPPENKENNLINIE"
