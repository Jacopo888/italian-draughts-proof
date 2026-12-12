"""Pin source files during an export; deletion skips a pinned folder."""

import contextlib
import fcntl
import os


@contextlib.contextmanager
def conserva(cartella, elimina=False):
    fd = os.open(os.path.join(cartella, "CONSERVA"), os.O_RDWR | os.O_CREAT, 0o644)
    try:
        try:
            fcntl.flock(fd, (fcntl.LOCK_EX | fcntl.LOCK_NB) if elimina else fcntl.LOCK_SH)
        except BlockingIOError:
            yield False
        else:
            yield True
    finally:
        os.close(fd)
