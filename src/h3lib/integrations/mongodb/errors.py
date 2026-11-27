"""Exception types for the MongoDB H3 integration.

These subclass :class:`h3lib.exceptions.H3LibError` so callers can catch all
library errors with one base type, while still distinguishing MongoDB-specific
failures.
"""

from __future__ import annotations

from h3lib.exceptions import H3LibError


class MongoH3Error(H3LibError):
    """Base error for the MongoDB H3 integration."""


class InvalidCoordinateError(MongoH3Error):
    """Raised when a latitude/longitude pair is out of range or not numeric."""


class InvalidH3IndexError(MongoH3Error):
    """Raised when an H3 index string is malformed or the wrong cell type."""


class ResolutionError(MongoH3Error):
    """Raised when an H3 resolution is outside the supported 0-15 range."""


class SchemaError(MongoH3Error):
    """Raised when a document does not match the configured H3 field layout."""
