"""One signed Studio package. The XZ payload is passed unchanged to the A/B receiver."""
import argparse
import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

from layout import MAX_UPLOAD, MIB, check

# Domain-separated ECDSA signature over the exact size and SHA-256 of the XZ file.
MAGIC = b"Microduck ZERO 3W Studio OTA v1\0"
MANIFEST = struct.Struct(f">{len(MAGIC)}sQ32s")
HEADER = MANIFEST.size + 1 + 72  # DER ECDSA P-256


def openssl(*args, data=b""):
    return subprocess.run(["openssl", *args], input=data, capture_output=True,
                          timeout=10, check=True).stdout


def verify(header, size, cert):
    check(len(header) == HEADER, "Invalid header")
    manifest = header[:MANIFEST.size]
    magic, length, digest = MANIFEST.unpack(manifest)
    n = header[MANIFEST.size]
    check(magic == MAGIC and length == size - HEADER and 0 < length <= MAX_UPLOAD
          and 0 < n <= 72 and not any(header[MANIFEST.size+1+n:]), "Invalid package")
    public = openssl("x509", "-in", cert, "-pubkey", "-noout")
    with tempfile.TemporaryDirectory() as folder:
        key, signature = Path(folder) / "key", Path(folder) / "signature"
        key.write_bytes(public)
        signature.write_bytes(header[MANIFEST.size+1:MANIFEST.size+1+n])
        openssl("dgst", "-sha256", "-verify", key, "-signature", signature, data=manifest)
    return dict(op="stage", size=length, sha256=digest.hex())


def pack(archive, dest, keys):
    with archive.open("rb") as src:
        check(src.read(6) == b"\xfd7zXZ\x00", "Expected an .img.xz")
        src.seek(0)
        digest = hashlib.file_digest(src, "sha256").digest()
        size = src.seek(0, 2)
        manifest = MANIFEST.pack(MAGIC, size, digest)
        sig = openssl("dgst", "-sha256", "-sign", keys / "client.key", data=manifest)
        header = manifest + bytes([len(sig)]) + sig.ljust(72, b"\0")
        verify(header, size + HEADER, keys / "client.pem")
        src.seek(0)
        with dest.open("xb") as output:
            output.write(header)
            shutil.copyfileobj(src, output, MIB)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--keys", type=Path, required=True)
    args = parser.parse_args()
    output = args.archive.with_suffix(".duck")
    pack(args.archive, output, args.keys)
    print(output)
