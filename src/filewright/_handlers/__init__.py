"""File-format handler registry — FileOps dispatches by extension here."""

from filewright._handlers.binary import BinaryHandler  # noqa: F401
from filewright._handlers.text import TextHandler  # noqa: F401
