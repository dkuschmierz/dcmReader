"""Definition of a DCM fixed characteristic line."""

from dcmReader.models.curve import DcmCharacteristicLine


class DcmFixedCharacteristicLine(DcmCharacteristicLine):
    """A characteristic line written with the FESTKENNLINIE keyword."""

    _type_name = "FESTKENNLINIE"
