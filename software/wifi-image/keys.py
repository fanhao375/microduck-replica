"""Generate the private signing key offline. Only client.pem goes on the board."""
import os
from pathlib import Path
import subprocess
import sys


def generate(folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec",
                    "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-days", "3650",
                    "-subj", "/CN=Microduck OTA", "-keyout", folder / "client.key",
                    "-out", folder / "client.pem"], check=True)


if __name__ == "__main__":
    os.umask(0o077)
    generate(Path(sys.argv[1]))
