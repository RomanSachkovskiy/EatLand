"""Publish checksummed downloads alongside the existing sealed transfers."""
from pathlib import Path
import json
import os
import shutil
import sys
import zipfile

from transfer import context, digest

kind = sys.argv[1]
folder = Path(os.environ["RUNNER_TEMP"]) / "o12"
folder.mkdir()
if kind == "android":
    primary, = (folder.parent / "apk").glob("*.apk")
    shutil.copyfile(primary, folder / "EatLand-O1.2-universal-debug.apk")
    for abi in ("armeabi-v7a", "arm64-v8a", "x86_64"):
        shutil.copyfile(f"apps/eatland/build/app/outputs/flutter-apk/app-{abi}-debug.apk",
                        folder / f"EatLand-O1.2-{abi}-debug.apk")
else:
    source = Path(sys.argv[2])
    with zipfile.ZipFile(folder / f"EatLand-O1.2-{kind}.zip", "x", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(source.rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(source))
version, = [line.split()[1] for line in Path("apps/eatland/pubspec.yaml").read_text().splitlines()
            if line.startswith("version:")]
record = context(kind)
record["version"] = version
record["files"] = {p.name: {"bytes": p.stat().st_size, "sha256": digest(p)} for p in folder.iterdir()}
(folder / "build.json").write_text(json.dumps(record, indent=2) + "\n")
(folder / "SHA256SUMS").write_text("".join(f"{digest(p)}  {p.name}\n" for p in sorted(folder.iterdir())))
