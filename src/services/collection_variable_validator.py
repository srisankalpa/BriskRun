"""Validation helpers for Postman collection variables."""

from collections.abc import Sequence

from src.models.collection_models import CollectionVariable


class VariableValidationError(ValueError):
    """Raised when collection variables contain empty or duplicate names."""


def validate_collection_variables(
    variables: Sequence[CollectionVariable],
) -> tuple[CollectionVariable, ...]:
    """Validate collection variables without altering valid Postman names.

    Ensures variable names are non-empty and unique. Never includes variable
    values in raised error messages so sensitive values are not leaked.
    """
    seen_keys: set[str] = set()
    validated: list[CollectionVariable] = []

    for index, variable in enumerate(variables, start=1):
        key = variable.key
        if not isinstance(key, str) or not key.strip():
            raise VariableValidationError(
                f"Variable row {index} has an empty name. Please enter a variable name."
            )
        if key in seen_keys:
            raise VariableValidationError(
                f"Duplicate variable name '{key}'. Variable names must be unique."
            )
        seen_keys.add(key)

        var_type = (variable.var_type or "string").strip() or "string"
        validated.append(
            CollectionVariable(
                key=key,
                value="" if variable.value is None else str(variable.value),
                var_type=var_type,
                description="" if variable.description is None else str(variable.description),
                enabled=bool(variable.enabled),
                current_value=(
                    None
                    if variable.current_value is None
                    else str(variable.current_value)
                ),
                source_index=variable.source_index,
            )
        )

    return tuple(validated)
