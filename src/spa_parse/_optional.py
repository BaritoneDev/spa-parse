import importlib
import warnings


def import_optional_dependency(
    name: str,
    extra: str = "",
    errors: str = "raise",
):
    """
    Import an optional dependency.

    Parameters
    ----------
    name : str
        The module name.
    extra : str
        Additional text to include in the ImportError message.
    errors : str {'raise', 'warn', 'ignore'}
        What to do when the dependency is not found.

        * raise : Raise an ImportError
        * warn : Emit a UserWarning and return None
        * ignore : Return None

    Returns
    -------
    maybe_module : Optional[ModuleType]
        The imported module, or None when it is missing and `errors`
        is 'warn' or 'ignore'.
    """
    if errors not in {"warn", "raise", "ignore"}:
        raise ValueError(f"invalid errors value: {errors!r}")

    try:
        return importlib.import_module(name)
    except ImportError as e:
        msg = (
            f"Missing optional dependency '{name}'. {extra} "
            f"Use pip or conda to install {name}."
        )

        if errors == "raise":
            raise ImportError(msg) from e

        if errors == "warn":
            warnings.warn(msg, UserWarning, stacklevel=2)

        return None
