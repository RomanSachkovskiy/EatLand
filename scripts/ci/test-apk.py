"""Receive the same-attempt instrumentation APK, installed only on a disposable AVD."""
import os
from pathlib import Path
import subprocess
import sys
import zipfile

from receive_apk import api
from transfer import context, digest

run = context("apk")
name = f'storage-tests-{run["run_id"]}-{run["run_attempt"]}'
base = f'repos/{run["repository"]}/actions'
item, = api(f'{base}/runs/{run["run_id"]}/artifacts?name={name}')["artifacts"]
if item["expired"] or item["name"] != name:
    raise ValueError("Invalid instrumentation artifact")
root = Path(sys.argv[1])
archive = root / "tests.zip"
with archive.open("xb") as stream:
    subprocess.run(["gh", "api", f'{base}/artifacts/{item["id"]}/zip'], stdout=stream, check=True, timeout=60)
if "sha256:" + digest(archive) != item["digest"]:
    raise ValueError("Invalid test transport")
with zipfile.ZipFile(archive) as z:
    entry, = z.infolist()
    if entry.filename != "app-debug-androidTest.apk" or entry.file_size > 16_000_000:
        raise ValueError("Invalid instrumentation package")
    (root / "test.apk").write_bytes(z.read(entry))
