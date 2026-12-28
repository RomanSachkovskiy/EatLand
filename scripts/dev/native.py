"""Record each JNI member's actual compression and PT_LOAD alignment."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

rows = {}
with zipfile.ZipFile(sys.argv[1]) as apk, tempfile.TemporaryDirectory() as work:
    for abi in sys.argv[2:] or ("armeabi-v7a", "arm64-v8a", "x86_64"):
        apk.getinfo(f"lib/{abi}/libsqlcipher.so")
    for item in apk.infolist():
        if not item.filename.startswith("lib/") or not item.filename.endswith(".so"):
            continue
        file = Path(work) / "library.so"
        file.write_bytes(apk.read(item))
        lines = subprocess.check_output(["readelf", "-lW", file], text=True).splitlines()
        align = [int(line.split()[-1], 16) for line in lines if line.lstrip().startswith("LOAD ")]
        if not align or min(align) < 16384 or item.compress_type != zipfile.ZIP_DEFLATED:
            sys.exit("JNI alignment or compression failure: " + item.filename)
        rows[item.filename] = dict(alignment=align, compression="deflate")
print(json.dumps(rows, indent=2))
