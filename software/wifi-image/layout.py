"""ZERO 3W GPT geometry. All offsets are in 512-byte sectors."""
import hashlib
import lzma
import os
import struct
import uuid
import zlib

SECTOR = 512
MIB = 1024**2
FIRST = 32768
ALIGN = 2048
BOOT = 256 * ALIGN
MAX_UPLOAD = 6 * 1024 * MIB
MAX_SOURCE = 32 * 1024 * ALIGN
MIN_SLOT = 6 * 1024 * ALIGN
MIN_DATA = 1024 * ALIGN
TYPE = uuid.UUID("0fc63daf-8483-4772-8e79-3d69d8477de4").bytes_le
HEADER = struct.Struct("<8s4I4Q16sQIII")
ENTRY = struct.Struct("<16s16sQQQ72s")


def check(ok, why):
    if not ok:
        raise ValueError(why)


def crc(data):
    return zlib.crc32(data) & 0xffffffff


def parse(header, entries):
    sig, ver, length, checksum, _, here, other, low, high, disk, pos, count, size, table = HEADER.unpack_from(header)
    check((sig, ver, length, count, size) == (b"EFI PART", 65536, 92, 128, 128), "Unsupported GPT")
    check(crc(header[:16] + bytes(4) + header[20:92]) == checksum, "Bad GPT checksum")
    check(len(entries) == 16384 and crc(entries) == table, "Bad partition table")
    return here, other, low, high, disk, pos


def source_layout(prefix):
    table = prefix[1024:17408]
    here, last, low, high, disk, pos = parse(prefix[512:1024], table)
    kind, _, start, end, *_ = ENTRY.unpack_from(table)
    check((here, pos, start, kind) == (1, 2, FIRST, TYPE) and not any(table[128:]),
          "Expected a single Microduck Linux partition starting at 16 MiB")
    check(low <= start < end <= high <= last - 33 and last < FIRST + MAX_SOURCE + 4096
          and end - start + 1 <= MAX_SOURCE, "Invalid source image size")
    return (end - start + 1) * SECTOR, (last + 1) * SECTOR, disk


def seed_parts(length):
    # Only BOOT and A are present in the flashable file. Leave 256 MiB in
    # the ext4 filesystem for the first boot and the management service.
    size = ((length + MIB - 1) // MIB + 256) * ALIGN
    return {"boot": (FIRST, BOOT), "A": (FIRST + BOOT, size)}


def parts(sectors):
    check(0 < sectors < 2**32, "Unsupported media size")
    end = (sectors - 33) // ALIGN * ALIGN
    first = FIRST + BOOT
    # Reserve at least 1 GiB for DATA, or ~1/16 of larger media.
    size = ((end - first - max(MIN_DATA, end // 16)) // (2 * ALIGN)) * ALIGN
    check(size >= MIN_SLOT, "Need space for two 6 GiB slots and DATA")
    return {"boot": (FIRST, BOOT), "A": (first, size), "B": (first + size, size),
            "data": (first + 2 * size, end - first - 2 * size)}


def gpt(mbr, sectors, partitions, disk_id):
    """Build deterministic primary/backup headers, retaining boot code and partition IDs."""
    table = bytearray(16384)
    disk = disk_id.bytes_le
    end = FIRST
    for i, (name, (start, size)) in enumerate(partitions.items()):
        check(start == end and size > 0 and start + size <= sectors - 33, "Bad GPT geometry")
        end = start + size
        ENTRY.pack_into(table, i*128, TYPE, uuid.uuid5(disk_id, name).bytes_le, start, end-1,
                        4 if i == 0 else 0, ("duck-" + name).encode("utf-16le"))

    def header(here, other, pos):
        data = bytearray(512)
        HEADER.pack_into(data, 0, b"EFI PART", 65536, 92, 0, 0, here, other, 2048,
                         sectors-34, disk, pos, 128, 128, crc(table))
        struct.pack_into("<I", data, 16, crc(data[:92]))
        return data

    front = bytearray(mbr[:512])
    check(front[450] == 0xee and front[510:512] == b"\x55\xaa", "Expected protective MBR")
    struct.pack_into("<I", front, 458, sectors-1)
    return front + header(1, sectors-1, 2) + table, table + header(sectors-1, 1, sectors-33)


def unpack(file):
    """Only one XZ stream. Limit the dictionary, output per call and total expansion."""
    dec = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=128*MIB)
    while not dec.eof:
        block = file.read(MIB) if dec.needs_input else b""
        check(block or not dec.needs_input, "Truncated XZ stream")
        out = dec.decompress(block, max_length=MIB)
        if out:
            yield out
    check(dec.check in (lzma.CHECK_CRC32, lzma.CHECK_CRC64, lzma.CHECK_SHA256)
          and not dec.unused_data and not file.read(1), "Missing XZ check or trailing data")


def sha(stream, size):
    h = hashlib.sha256()
    while size:
        buf = stream.read(min(size, MIB))
        check(buf, "Unexpected end of image")
        h.update(buf)
        size -= len(buf)
    return h.hexdigest()


def write_root(file, target, loader_hash, capacity):
    blocks = unpack(file)
    prefix = bytearray()
    for block in blocks:
        prefix.extend(block)
        if len(prefix) >= FIRST*512:
            break
    begin = FIRST * 512
    check(len(prefix) >= begin, "Short image")
    size, total, disk = source_layout(prefix)
    check(hashlib.sha256(prefix[64*512:begin]).hexdigest() == loader_hash,
          "Image uses another bootloader")
    check(size <= capacity, "Image exceeds inactive slot")
    expected = hashlib.sha256()
    tail = bytearray()
    offset = 0

    def write(block):
        nonlocal offset
        check(offset + len(block) <= total - begin, "Image larger than GPT")
        count = min(max(0, size-offset), len(block))
        if count:
            check(target.write(block[:count]) == count, "Short partition write")
            expected.update(block[:count])
        tail.extend(block[count:])
        check(len(tail) <= 4096*512, "Unexpected GPT padding")
        offset += len(block)

    write(prefix[begin:])
    for block in blocks:
        write(block)
    check(offset == total - begin and len(tail) >= 33*512, "Incomplete image")
    # Armbian puts the secondary array immediately after rootfs, before padding.
    index = HEADER.unpack_from(tail[-512:])[-4]*512 - begin - size
    check(0 <= index <= len(tail) - 33*512, "Unexpected backup table offset")
    entries = tail[index:index+16384]
    backup = parse(tail[-512:], entries)
    check(backup[0] == total//512-1 and backup[1] == 1 and backup[4] == disk
          and entries == prefix[1024:17408], "Invalid backup GPT")
    target.flush()
    os.fsync(target.fileno())
    if hasattr(os, 'posix_fadvise'):
        os.posix_fadvise(target.fileno(), 0, size, os.POSIX_FADV_DONTNEED)
    target.seek(0)
    check(sha(target, size) == expected.hexdigest(), "Partition readback mismatch")
    return expected.hexdigest()
