"""Pad a verified raw OTA installer for a whole-medium write. No device I/O."""
import argparse
import hashlib
import os
from pathlib import Path
import tempfile
import uuid

from layout import ALIGN, BOOT, ENTRY, FIRST, MIB, SECTOR, check, gpt, parse, parts


def validate_seed(stream, sectors):
    target = parts(sectors)
    stream.seek(0)
    prefix = stream.read(17408)
    table = prefix[1024:]
    _, last, _, _, disk, _ = parse(prefix[512:1024], table)
    _, _, start, end, *_ = ENTRY.unpack_from(table, ENTRY.size)
    size = end - start + 1
    check(start == FIRST + BOOT and 0 < size <= target["A"][1] and last + 1 == end + 1 + ALIGN,
          "Installer does not fit the selected medium")
    seed = {"boot": (FIRST, BOOT), "A": (start, size)}
    front, backup = gpt(prefix, last + 1, seed, uuid.UUID(bytes_le=disk))
    check(prefix == front and stream.seek(0, os.SEEK_END) == (last + 1) * SECTOR,
          "Expected an unexpanded OTA installer")
    stream.seek(-len(backup), os.SEEK_END)
    check(stream.read() == backup, "Damaged installer GPT")


def export(source, output, expected, sectors):
    check(source.is_file() and not os.path.lexists(output), "Use a regular installer and a new output file")
    with source.open("rb") as src, tempfile.NamedTemporaryFile(dir=output.parent) as tmp:
        validate_seed(src, sectors)
        src.seek(0)
        digest = hashlib.sha256()
        while block := src.read(MIB):
            digest.update(block)
            tmp.write(block)
        check(digest.hexdigest() == expected, "Installer SHA-256 mismatch")
        # Leave the seed GPT unchanged for firstboot.expand(). The zero tail must
        # be written by a raw writer that does not skip sparse ranges.
        tmp.truncate(sectors * SECTOR)
        tmp.flush()
        os.fsync(tmp.fileno())
        os.link(tmp.name, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installer", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--sha256", required=True, help="Trusted digest of the uncompressed installer")
    parser.add_argument("--sectors", type=int, required=True, help="Exact number of 512-byte sectors")
    args = parser.parse_args()
    export(args.installer, args.output, args.sha256, args.sectors)
    print(args.output, args.sectors * SECTOR, "bytes")
