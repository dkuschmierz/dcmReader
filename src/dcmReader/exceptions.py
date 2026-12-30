"""Public DCM errors."""


class DcmError(ValueError):
    """Base error for DCM operations."""


class DcmParseError(DcmError):
    """Invalid syntax."""


class DcmValidationError(DcmError):
    """Invalid document or entry."""


class DcmDimensionError(DcmValidationError):
    """Inconsistent dimensions."""


class DcmDuplicateNameError(DcmValidationError):
    """Ambiguous lookup or merge."""


class DcmUnsupportedFormatError(DcmParseError):
    """Invalid or unsupported format version."""


class DcmSerializationError(DcmError):
    """Payload cannot be represented in DCM."""
