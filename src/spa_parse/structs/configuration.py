"""
Blocks of configurations (.con), of reports, and the wheel records of
experiments (docs/format/native-files.md).
"""

from ..binary import BinaryStruct, Bytes, CString, SizeMismatchError, UInt16, UInt32


class _ByKind(BinaryStruct):
    """An item whose first field, kind, tells how long it is."""

    TRAILING = "any"
    _SIZES = {}

    kind = UInt16(0x00)

    def _size(self):
        kind = UInt16(0).read(self._file, self._offset)
        return self._SIZES.get(kind, self.available_size)

    SIZE = _size

    @classmethod
    def minimum_size(cls):
        return 6

    @property
    def _partial_size(self):
        return self.size


class MenuItem(_ByKind):
    """
    Key 0xA1: a change to OMNIC's menus.

    kind 0: the state of a standard item (id and flags only); 1: a popup menu
    with a name; 4-6: an added item with a name and a command.
    """

    _SIZES = {0: 0x006, 1: 0x056, 4: 0x156, 5: 0x156, 6: 0x156}

    id = UInt16(0x02)                                 # of an added item: the item it follows
    flags = UInt16(0x04)
    name = CString(0x006, 80)
    command = CString(0x056, 256)                     # e.g. "[invoke ViewLibrary Select]"


class ToolbarButton(_ByKind):
    """Key 0xA2: a standard toolbar button (kind 0); see ToolbarCommand."""

    _SIZES = {0: 0x156}

    id = UInt16(0x02)
    flags = UInt16(0x04)
    name = CString(0x006, 80)
    tooltip = CString(0x106, 80)

    command = None


class ToolbarCommand(BinaryStruct):
    """Key 0xA2 with kind 4-6: a button for a command."""

    kind = UInt16(0x000)
    id = UInt16(0x002)
    flags = UInt16(0x004)
    image = UInt16(0x006)
    name = CString(0x008, 80)
    tooltip = CString(0x108, 80)
    command = CString(0x158, 256)

    SIZE = 0x258


class ToolbarState(BinaryStruct):
    """Key 0xAD: button size and style of the toolbar."""

    width = UInt16(0x06)
    height = UInt16(0x08)
    style = UInt16(0x0A)
    toggle = UInt16(0x0C)

    SIZE = 0x0E
    TRAILING = "any"


class WheelRecord(BinaryStruct):
    """
    A 0x82 block of class 0x40 in experiments: the position a wheel is set to.
    """

    position = UInt32(0x00)
    name = CString(0x04, 40)                          # "ValidationWheel", "ScreenWheel", "Polarizer", ...

    SIZE = 0x2C


class Signature(BinaryStruct):
    """
    Key 0xC7: the electronic signature of a quant method or report.

    The signature is not verified here.
    """

    version = UInt16(0x00)
    signature_length = UInt32(0x04)

    TRAILING = "any"

    @property
    def signature(self):
        return self._file.read(self._offset + 8, self.signature_length)

    @property
    def public_key(self):
        """The signer's key as a CryptoAPI PUBLICKEYBLOB."""
        start = self._offset + 8 + self.signature_length
        length = UInt32(0).read(self._file, start)

        if 12 + self.signature_length + length > self.available_size:
            raise SizeMismatchError("Signature: the key runs past the block")

        return self._file.read(start + 4, length)


class SignatureText(BinaryStruct):
    """Key 0xD6: who signed, when and why, as OMNIC shows it."""

    byte_length = UInt32(0x00)

    TRAILING = "any"

    def _size(self):
        return 4 + self.byte_length

    SIZE = _size

    @property
    def text(self):
        return self._file.read(self._offset + 4, self.byte_length).decode("utf-16-le", "replace").rstrip("\x00")


def toolbar_struct(kind):
    return ToolbarCommand if kind in (4, 5, 6) else ToolbarButton
