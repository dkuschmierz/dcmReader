"""Compatibility imports for the original module path."""

from .models.entry import DcmEntry, _format_data, _MetadataField, _quote

__all__ = ["_MetadataField", "DcmEntry", "_quote", "_format_data"]
