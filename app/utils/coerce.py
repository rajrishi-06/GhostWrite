"""Value coercion shared by the settings schema and the history store.

Both read JSON that a person may have edited by hand, and both used to
coerce booleans with a bare ``bool(value)``. That is wrong for exactly the
strings people actually write: ``bool("false")`` is ``True``, and so are
``"no"``, ``"off"`` and ``"0"``. Turning a setting off by hand therefore
turned it on.
"""

from __future__ import annotations

from typing import Any

_TRUTHY = frozenset({"true", "yes", "on", "1", "y", "t"})
_FALSEY = frozenset({"false", "no", "off", "0", "n", "f", "none", "null", ""})


def to_bool(value: Any, default: bool = False) -> bool:
    """Interpret ``value`` as a boolean.

    Real booleans and numbers pass through the obvious way. Strings are
    matched case-insensitively against the usual spellings. Anything
    unrecognisable falls back to ``default`` rather than guessing.

    Args:
        value: The raw value, typically straight from JSON.
        default: Returned when ``value`` carries no clear intent.

    Returns:
        The interpreted boolean.
    """
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in _TRUTHY:
            return True
        if text in _FALSEY:
            return False
        return default
    return default
