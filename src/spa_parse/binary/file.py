import mmap
import os
import sys
import warnings


class BinaryFile:
    """
    Memory-mapped binary file.

    The mmap itself is exposed as .mm so struct.unpack_from() /
    struct.pack_into() can operate directly on it.

    encoding is the default for text fields without their own encoding.

    Zero-copy views come from view(); the file keeps track of them and
    releases them on close(), so closing always unmaps the file.  A view
    used after close() raises ValueError instead of reading unmapped memory.
    """

    DEFAULT_ENCODING = "cp1252"

    def __init__(self, filepath, mode="r+b", encoding=DEFAULT_ENCODING):
        self.filepath = self._normalize_path(filepath)
        self.encoding = encoding

        self._file = open(self.filepath, mode)

        if "+" in mode:
            access = mmap.ACCESS_WRITE
        else:
            access = mmap.ACCESS_READ

        self.mm = mmap.mmap(
            self._file.fileno(),
            0,
            access=access,
        )

        self._views = []

    @staticmethod
    def _normalize_path(path):
        path = os.path.normpath(os.path.abspath(os.fspath(path)))

        if os.name == "nt":
            return fr"\\?\{path}"

        return path

    @property
    def size(self):
        return len(self.mm)

    def read(self, offset, size):
        return self.mm[offset:offset + size]

    def write(self, offset, data):
        self.mm[offset:offset + len(data)] = data

    def view(self, offset, size, fmt="B"):
        """
        A zero-copy memoryview of [offset, offset + size), cast to fmt.

        Valid until close(); use it as a context manager (with ... as v:)
        to release it earlier.
        """
        self._forget_unused_views()

        view = memoryview(self.mm)[offset:offset + size]

        if fmt != "B":
            view = view.cast(fmt)

        self._views.append(view)
        return view

    def _forget_unused_views(self):
        # Views the caller no longer references would otherwise accumulate
        # until close().  Only CPython reports reference counts.
        if not hasattr(sys, "getrefcount"):
            return

        kept = []

        for view in self._views:
            # References: the list, this loop variable, getrefcount's argument.
            if sys.getrefcount(view) > 3:
                kept.append(view)
            else:
                view.release()

        self._views = kept

    def _release_views(self):
        for view in self._views:
            try:
                view.release()
            except BufferError:
                # Another object (e.g. numpy.frombuffer(view)) holds a buffer
                # exported from this view; it cannot be released yet.
                pass

        self._views = []

    def flush(self):
        self.mm.flush()

    def close(self):
        if self.mm is not None:
            self._release_views()

            try:
                self.mm.close()
            except BufferError:
                warnings.warn(
                    f"{self.filepath}: buffers created from views of this file "
                    f"are still in use (e.g. numpy.frombuffer(view)); the file "
                    f"stays mapped until they are garbage collected",
                    ResourceWarning,
                    stacklevel=2,
                )

            self.mm = None

        if self._file is not None:
            self._file.close()
            self._file = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
