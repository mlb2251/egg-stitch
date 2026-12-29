"""E-graph based library learning modulo rewrite rules."""

import json
from typing import Any, Iterable

from . import _core

__all__ = ["compress"]


def compress(
    programs: Iterable[str], *, search: str, rules: Iterable[str] = (), **options: Any
) -> dict[str, Any]:
    """Learn abstractions from s-expression programs.

    ``search`` is "best-first" or "smc". Each rule is a line of a rewrites file,
    e.g. "add-comm: (+ ?a ?b) => (+ ?b ?a)". Other options are the egg-stitch
    command-line flags with underscores, e.g. ``num_abstractions=3`` or
    ``roll_over=True``; None and False leave a flag unset.

    Returns the contents of the JSON file the command line writes to --output,
    whose main entries are described in the README.
    Raises ValueError on invalid input.
    """
    if isinstance(programs, str) or isinstance(rules, str):
        raise TypeError("programs and rules must be lists of strings, not a string")
    for name in ("input", "output"):
        if name in options:
            raise TypeError(f"{name!r} is only meaningful on the command line")
    flags = []
    for name, value in {"search": search, **options}.items():
        flag = "--" + name.replace("_", "-")
        if value is True:
            flags.append(flag)
        elif value is not None and value is not False:
            flags.append(f"{flag}={value}")
    result = json.loads(_core.compress(list(programs), "\n".join(rules), flags))
    # The JSON omits an empty library.
    result.setdefault("library", [])
    return result
