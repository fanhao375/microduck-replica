#!/usr/bin/env python3
"""Embed a freshly compiled DTBO; no board addresses are baked into the source."""
from pathlib import Path
import sys

if __name__ == '__main__':
    data = Path(sys.argv[1]).read_bytes()
    if data[:4] != b'\xd0\x0d\xfe\xed':
        raise SystemExit('expected flattened device tree blob')
    rows = [', '.join('0x%02x' % byte for byte in data[i:i + 16])
            for i in range(0, len(data), 16)]
    Path(sys.argv[2]).write_text('static const unsigned char overlay_blob[] __aligned(8) = {\n'
                                 + ',\n'.join(rows) + '\n};\n')
