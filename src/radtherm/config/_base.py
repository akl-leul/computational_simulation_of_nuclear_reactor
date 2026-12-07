"""Shared base model and error formatting for all configuration models."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, ValidationError

from radtherm.utils.exceptions import ConfigError

__all__ = ["FrozenModel", "format_validation_error"]

_VALUE_ERROR_PREFIX = "Value error, "
_ROOT_LOCATION = "case"


def _format_input(value: Any) -> str:
    if isinstance(value, bool | int | float | str):
        return f" = {value!r}"
    return ""


def format_validation_error(exc: ValidationError, root: str | None = None) -> list[str]:
    """Convert a pydantic error into one readable line per problem.

    Args:
        exc: The pydantic validation error.
        root: Location prefix for model-level errors (defaults to ``"case"``).

    Returns:
        Lines such as ``"geometry.fuel_radius_m = -0.001: Input should be greater than 0"``.
    """
    lines: list[str] = []
    for err in exc.errors(include_url=False):
        location = ".".join(str(part) for part in err["loc"]) or (root or _ROOT_LOCATION)
        message = str(err["msg"]).removeprefix(_VALUE_ERROR_PREFIX)
        value = _format_input(err.get("input")) if err["type"] != "value_error" else ""
        for part in message.splitlines():
            if part.strip():
                lines.append(f"{location}{value}: {part.strip()}")
    return lines


class FrozenModel(BaseModel):
    """Immutable, strict base model: unknown keys are rejected and defaults are validated."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        validate_default=True,
        str_strip_whitespace=True,
    )

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any], *, source: str | None = None) -> Self:
        """Validate ``data`` and build the model, raising :class:`ConfigError` on failure.

        Args:
            data: Raw input (e.g. parsed TOML).
            source: Optional origin (file path) quoted in the error message.

        Raises:
            ConfigError: With one entry in ``problems`` per violation.
        """
        try:
            return cls.model_validate(data)
        except ValidationError as exc:
            problems = format_validation_error(exc)
            origin = f" in {source}" if source else ""
            header = f"Invalid {cls.__name__} configuration{origin} ({len(problems)} problem(s)):"
            raise ConfigError(
                "\n  - ".join([header, *problems]), problems=problems
            ) from exc

    def replace(self, **changes: Any) -> Self:
        """Return a re-validated copy with top-level fields replaced.

        Unlike ``model_copy(update=...)``, this runs all validators again.
        """
        data = self.model_dump(round_trip=True)
        data.update(changes)
        return self.from_mapping(data)
