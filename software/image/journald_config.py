"""Repair the known ZERO 3W factory journald configuration damage offline."""

from contextlib import ExitStack, contextmanager
import os
from pathlib import Path
import stat
import sys
from uuid import uuid4


CONFIG = "journald.conf"
KNOWN_BAD = b"\xff" * 1431
EMPTY_JOURNAL = b"[Journal]\n"
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


@contextmanager
def config_directory(root, *parts):
    if Path(root).resolve() == Path("/"):
        raise ValueError("journald.conf requires an offline image root")
    with ExitStack() as stack:
        fd = os.open(root, DIRECTORY)
        stack.callback(os.close, fd)
        for part in parts:
            fd = os.open(part, DIRECTORY, dir_fd=fd)
            stack.callback(os.close, fd)
        yield fd


def read_regular(directory, name):
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    except FileNotFoundError:
        return None, None
    with os.fdopen(fd, "rb") as stream:
        metadata = os.fstat(stream.fileno())
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError(f"{name} must be a regular file")
        return stream.read(), metadata


def validate(data):
    if data is not None:
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as error:
            raise ValueError("journald.conf is not valid UTF-8") from error
        if b"\0" in data:
            raise ValueError("journald.conf contains NUL bytes")


def repair(root):
    """Return the primary config expected on delivery, or None if absent."""
    with config_directory(root, "etc", "systemd") as directory:
        data, original = read_regular(directory, CONFIG)
        if data != KNOWN_BAD:
            validate(data)
            return data

        temporary = f".journald.conf.{uuid4().hex}"
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "wb") as stream:
                metadata = os.fstat(stream.fileno())
                if (metadata.st_uid, metadata.st_gid) != (original.st_uid, original.st_gid):
                    os.fchown(stream.fileno(), original.st_uid, original.st_gid)
                os.fchmod(stream.fileno(), stat.S_IMODE(original.st_mode))
                stream.write(EMPTY_JOURNAL)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, CONFIG, src_dir_fd=directory, dst_dir_fd=directory)
            os.fsync(directory)
        finally:
            try:
                os.unlink(temporary, dir_fd=directory)
            except FileNotFoundError:
                pass
        print("Repaired known corrupt ZERO 3W journald.conf")
        return EMPTY_JOURNAL


def verify(root, expected):
    with config_directory(root, "etc", "systemd") as directory:
        data, _ = read_regular(directory, CONFIG)
    validate(data)
    if data != expected:
        raise ValueError("journald.conf differs in the final image readback")


def repair_radxa_root(root):
    """Board guard for the manual Armbian R1 image build."""
    with config_directory(root, "etc") as directory:
        release, _ = read_regular(directory, "armbian-release")
    if release and b"BOARD=radxa-zero3" in release.splitlines():
        repair(root)


if __name__ == "__main__":
    try:
        repair_radxa_root(sys.argv[1])
    except (OSError, ValueError) as error:
        sys.exit(f"journald.conf: {error}")
