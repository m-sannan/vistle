"""A log file that never grows past a size limit.

When the next line would take the file past max_bytes, the file is renamed to
<path>.1 (replacing any older .1) and a new file is started. Safe to call from
several threads. on_rotate, if given, is called with the new file object after
each rotation (main.py uses it to point faulthandler at the new file).
"""

import os
import threading


class SizeCappedLog:
    def __init__(self, path, max_bytes=1_000_000, on_rotate=None):
        self.path = path
        self.max_bytes = int(max_bytes)
        self.on_rotate = on_rotate
        self._lock = threading.Lock()
        self._file = None
        self._size = 0
        self._open()

    def _open(self):
        self._file = open(self.path, "a", encoding="utf-8", newline="\n")
        try:
            self._size = os.path.getsize(self.path)
        except OSError:
            self._size = 0

    def _rotate(self):
        try:
            if self._file is not None:
                self._file.close()
        except Exception:
            pass
        self._file = None
        try:
            os.replace(self.path, self.path + ".1")
            moved = True
        except OSError:
            # Windows: another process (a second launch) may hold the file open.
            # Keep appending and try again after another max_bytes.
            moved = False
        self._open()
        if not moved:
            self._size = 0
        if self.on_rotate is not None:
            try:
                self.on_rotate(self._file)
            except Exception:
                pass

    @property
    def file(self):
        return self._file

    def write_line(self, text):
        data = str(text).rstrip("\n") + "\n"
        n = len(data.encode("utf-8"))
        with self._lock:
            if self._file is None:
                return
            if self._size > 0 and self._size + n > self.max_bytes:
                self._rotate()
            self._file.write(data)
            self._file.flush()
            self._size += n

    def flush(self):
        with self._lock:
            if self._file is not None:
                try:
                    self._file.flush()
                except Exception:
                    pass

    def fileno(self):
        with self._lock:
            return self._file.fileno()

    def close(self):
        with self._lock:
            if self._file is not None:
                try:
                    self._file.close()
                except Exception:
                    pass
                self._file = None
