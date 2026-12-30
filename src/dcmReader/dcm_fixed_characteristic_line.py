"""Definition of a DCM fixed characteristic line."""

from dcmReader.dcm_characteristic_line import DcmCharacteristicLine


class DcmFixedCharacteristicLine(DcmCharacteristicLine):
    """A characteristic line written with the FESTKENNLINIE keyword."""

    _type_name = "FESTKENNLINIE"
