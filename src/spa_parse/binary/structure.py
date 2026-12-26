from .errors import FieldOverlapError, SizeMismatchError
from .fields import Field


# ============================================================================
# Binary structure machinery
# ============================================================================

class BinaryStructMeta(type):
    """
    Collect fields and validate their layout at class-definition time.
    """

    def __new__(mcls, name, bases, namespace):
        # Fields and SIZE are inherited from BinaryStruct bases; the class's
        # own definitions take precedence.
        inherited = {}
        declared_size = None

        for base in reversed(bases):
            inherited.update(dict(getattr(base, "_fields", ())))

            if getattr(base, "_declared_size", None) is not None:
                declared_size = base._declared_size

        own = {
            field_name: field
            for field_name, field in namespace.items()
            if isinstance(field, Field)
        }

        fields = list({**inherited, **own}.items())

        fields.sort(
            key=lambda item: item[1].offset
        )

        previous_name = None
        previous_field = None

        for field_name, field in fields:
            if field.overlay:
                continue

            if (
                previous_field is not None
                and field.offset < previous_field.end
            ):
                raise FieldOverlapError(
                    f"{name}: fields overlap: "
                    f"{previous_name} "
                    f"[0x{previous_field.offset:X}, "
                    f"0x{previous_field.end:X}) and "
                    f"{field_name} "
                    f"[0x{field.offset:X}, "
                    f"0x{field.end:X})"
                )

            previous_name = field_name
            previous_field = field

        minimum_size = max(
            (field.end for _, field in fields),
            default=0,
        )

        declared_size = namespace.get("SIZE", declared_size)

        if (
            declared_size is not None
            and not callable(declared_size)
            and declared_size < minimum_size
        ):
            raise FieldOverlapError(
                f"{name}: SIZE 0x{declared_size:X} is smaller "
                f"than last field end 0x{minimum_size:X}"
            )

        cls = super().__new__(mcls, name, bases, namespace)

        cls._fields = fields
        cls._minimum_size = minimum_size
        cls._declared_size = declared_size

        return cls


class BinaryStruct(metaclass=BinaryStructMeta):
    SIZE = None

    # What check_size allows beyond the struct within its available region:
    # None (nothing), "zero" (NUL padding) or "any".
    TRAILING = None

    # False in OMNIC's own files (experiments, configurations, ...), whose
    # blocks can end in leftover memory; set by build_payload.
    _strict = True

    # Bytes the block holds, for layouts that may stop early: fields beyond it
    # read as None.  None: every field is there (check_size sees to that).
    @property
    def _partial_size(self):
        return self._older_size()

    # Sizes of older versions of a fixed layout: the same layout, ending
    # earlier.
    OLDER_SIZES = ()

    def _older_size(self):
        return self._available_size if self._available_size in self.OLDER_SIZES else None

    def __init__(
        self,
        file,
        offset=0,
        available_size=None,
    ):
        self._file = file
        self._offset = offset
        self._available_size = available_size

    @property
    def offset(self):
        return self._offset

    @property
    def available_size(self):
        return self._available_size

    @classmethod
    def minimum_size(cls):
        return min((cls._minimum_size, *cls.OLDER_SIZES))

    @classmethod
    def declared_size(cls):
        return cls._declared_size

    @property
    def size(self):
        # Through the class, so a callable SIZE is not bound to self twice.
        size = type(self)._declared_size

        if callable(size):
            return size(self)

        older = self._older_size()

        return size if older is None else older

    @property
    def trailing_size(self):
        """
        Bytes available beyond the struct's size (0 when unknown).
        """
        size = self.size

        if size is None:
            size = self.minimum_size()

        if self.available_size is None:
            return 0

        return max(self.available_size - size, 0)

    def check_size(self):
        """
        Check the struct against the size its header gives it (available_size).

        The struct may not extend past it; bytes beyond the struct are allowed
        only as TRAILING says.  Raises SizeMismatchError.
        """
        expected = self.size
        available = self.available_size

        if expected is None or available is None:
            return

        name = type(self).__name__

        if expected > available:
            raise SizeMismatchError(
                f"{name}: needs {expected} bytes, its header gives {available}"
            )

        extra = available - expected

        if not extra or self.TRAILING == "any":
            return

        if self.TRAILING == "zero":
            tail = self._file.read(self._offset + expected, extra)

            if not tail.strip(b"\x00"):
                return

            raise SizeMismatchError(
                f"{name}: {extra} bytes after the {expected}-byte struct are not NUL padding"
            )

        raise SizeMismatchError(
            f"{name}: its header gives {available} bytes, the struct is {expected}"
        )

    def validate_size(self):
        expected = self.size
        available = self.available_size

        if expected is None or available is None:
            return

        if expected != available:
            raise SizeMismatchError(
                f"{type(self).__name__}: "
                f"expected {expected} bytes, "
                f"section provides {available} bytes"
            )

    @classmethod
    def fields(cls):
        return cls._fields

    def __repr__(self):
        fields = []

        for name, field in self._fields:
            try:
                value = getattr(self, name)
            except Exception as exc:
                value = f"<error: {exc}>"

            fields.append(
                f"{name}={value!r}"
            )

        return (
            f"{type(self).__name__}("
            + ", ".join(fields)
            + ")"
        )
