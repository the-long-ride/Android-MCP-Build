"""Interpret a bounded, read-only subset of Code Mode syntax.

This is a statement parser, not a Python or JavaScript runtime.
"""

import re
from collections.abc import Callable, Mapping

_IDENTIFIER = r"[A-Za-z_][A-Za-z0-9_]{0,31}"
_REFERENCE = rf"{_IDENTIFIER}(?:\.{_IDENTIFIER})?"
_CALL = re.compile(
    rf"const\s+({_IDENTIFIER})\s*=\s*await\s+tools\.({_IDENTIFIER})\(\s*\{{\s*\}}\s*\)"
)
_MAX_BYTES = 4096
_MAX_CALLS = 8
_MAX_RESULTS = 8


def code_mode_enabled(cli: bool | None, environment: str | None) -> bool:
    return cli if cli is not None else (environment or "").strip().lower() in {"1", "true", "on"}


def run_code_mode(
    script: str, actions: Mapping[str, Callable[[], dict[str, bool | int | None]]]
) -> dict:
    """Validate the whole program before touching any action."""
    if len(script) > _MAX_BYTES or len(script.encode("utf-8", errors="replace")) > _MAX_BYTES:
        raise ValueError(f"Code Mode script must fit in {_MAX_BYTES} bytes")
    statements = [statement.strip() for statement in script.strip().removesuffix(";").split(";")]
    if not 2 <= len(statements) <= _MAX_CALLS + 1:
        raise ValueError(f"Use 1 to {_MAX_CALLS} tool calls followed by return")
    calls: list[tuple[str, str]] = []
    aliases: set[str] = set()
    for statement in statements[:-1]:
        match = _CALL.fullmatch(statement)
        if match is None:
            raise ValueError("Use 'const alias = await tools.name({});'")
        alias, name = match.groups()
        if alias in aliases or name not in actions:
            raise ValueError("Duplicate alias or unavailable Code Mode tool")
        calls.append((alias, name))
        aliases.add(alias)

    match = re.fullmatch(r"return\s+(.+)", statements[-1])
    if match is None:
        raise ValueError("End with 'return alias;' or 'return [alias, alias.key];'")
    expression = match[1].strip()
    is_list = expression.startswith("[") and expression.endswith("]")
    refs = [ref.strip() for ref in expression[1:-1].split(",")] if is_list else [expression]
    if len(refs) > _MAX_RESULTS:
        raise ValueError("Return at most 8 results")
    parsed: list[list[str]] = []
    for ref in refs:
        if not re.fullmatch(_REFERENCE, ref):
            raise ValueError("Return aliases or their fields only")
        parts = ref.split(".")
        if parts[0] not in aliases:
            raise ValueError("Return references an unknown alias")
        parsed.append(parts)

    values = {alias: actions[name]() for alias, name in calls}
    results = []
    for parts in parsed:
        value = values[parts[0]]
        if len(parts) == 1:
            results.append(value)
        elif parts[1] in value:
            results.append(value[parts[1]])
        else:
            raise ValueError("Return references an unavailable field")
    return {"result": results if is_list else results[0]}
