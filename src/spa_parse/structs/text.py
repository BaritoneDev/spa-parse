from ..binary import BinaryStruct, decode_text, encode_text


class TextSection(BinaryStruct):
    """
    A section that is a single NUL-terminated string, NUL-padded to the
    section length (to a multiple of 4 in all samples).  NULs at either end
    are treated as padding: one sample history starts with 4 NUL bytes.

    The text is decoded with the file's encoding.  Writing keeps the
    section length: the new text must leave room for its NUL terminator.
    """

    def _size(self):
        return self.available_size

    SIZE = _size

    def _read(self):
        return self._file.read(self._offset, self.available_size).strip(b"\x00")

    def _write(self, raw):
        if len(raw) >= self.available_size:
            raise ValueError(
                f"text requires {len(raw) + 1} bytes including its NUL, "
                f"but the section only has {self.available_size}"
            )

        self._file.write(self._offset, raw.ljust(self.available_size, b"\x00"))

    @property
    def text(self):
        return decode_text(self._read(), self._file.encoding)

    @text.setter
    def text(self, value):
        self._write(encode_text(value, self._file.encoding))

    def __repr__(self):
        return f"{type(self).__name__}(text={self.text!r})"


class Comment(TextSection):
    """
    SECTION_TYPES.USER_TEXT_COMMENT_BOX.

    Each line is stored as its own NUL-terminated string (225 samples with
    two-line comments; the history quotes the same comment with CR LF
    between the lines).  .lines gives the strings, .text joins them with
    CR LF; writing .text splits it again.
    """

    @property
    def lines(self):
        encoding = self._file.encoding
        return [decode_text(line, encoding) for line in self._read().split(b"\x00")]

    @property
    def text(self):
        return "\r\n".join(self.lines)

    @text.setter
    def text(self, value):
        encoding = self._file.encoding
        lines = value.replace("\r\n", "\n").split("\n")
        self._write(b"\x00".join(encode_text(line, encoding) for line in lines))


class DescriptionAndHistory(TextSection):
    """
    SECTION_TYPES.DESCRIPTION_AND_HISTORY: the acquisition and processing
    history, CR LF separated and tab indented, in the language of the
    OMNIC installation.  Not parsed further.
    """
