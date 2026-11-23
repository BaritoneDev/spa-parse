class BinaryFormatError(ValueError):
    pass


class FieldOverlapError(BinaryFormatError):
    pass


class SizeMismatchError(BinaryFormatError):
    pass
