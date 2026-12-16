"""Transfer only current-attempt SDK, APK and resolved graphs."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

PRODUCER = {"sdk": "public-tree", "apk": "android", "android": "android",
            "telegram": "telegram", "pub": "web"}
FILES = {"apk": ["app-debug.apk"], "android": ["android-dependencies.json"],
         "telegram": ["telegram-dependencies.json"],
         "pub": ["flutter-dependencies.json", "dart-sdk-dependencies.json"]}
VARIANT = dict(variant="debug", defines={"EATLAND_API_ORIGIN": ""}, flutter="3.50.3",
               dart="3.14.3", jdk="21.0.13.1+2", gradle="9.3.1", agp="9.1.1",
               android="36", build_tools="36.0.0", ndk="28.2.13676358",
               generator="7.28.0")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def context(kind):
    fields = ("REPOSITORY", "REF", "SHA", "WORKFLOW_REF", "RUN_ID", "RUN_ATTEMPT")
    record = {key.lower(): os.environ["GITHUB_" + key] for key in fields}
    record["branch"] = os.environ["GITHUB_REF_NAME"]
    if subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip() != record["sha"]:
        raise ValueError("Checkout differs from event SHA")
    record["tree"] = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], text=True).strip()
    record.update(producer=PRODUCER[kind], kind=kind)
    if kind == "apk":
        record.update(VARIANT)
    return record


def manifest(folder, kind, provenance):
    if folder.is_symlink() or any(p.is_symlink() for p in folder.rglob("*")):
        raise ValueError("Links in transfer")
    paths = sorted(p for p in folder.rglob("*") if p.is_file() and p != folder / "manifest.json")
    files = {p.relative_to(folder).as_posix(): digest(p) for p in paths}
    if kind == "sdk":
        if not {"packages/sdk-dart/pubspec.yaml"} <= files.keys() or not any(
                name.startswith("packages/sdk-kotlin/") and name.endswith(".kt") for name in files):
            raise ValueError("Missing generated SDK")
        if any(not name.startswith(("packages/sdk-dart/", "packages/sdk-kotlin/")) for name in files):
            raise ValueError("Unexpected SDK path")
    elif set(files) != set(FILES[kind]) or any(not p.stat().st_size for p in paths):
        raise ValueError("Missing or unexpected payload")
    return json.dumps(dict(provenance, files=files), sort_keys=True).encode()


def verify(folder, kind, provenance, expected):
    data = manifest(folder, kind, provenance)
    if (folder / "manifest.json").read_bytes() != data or hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Untrusted transfer or payload digest")


def main():
    action, kind, directory = sys.argv[1:4]
    folder = Path(directory)
    provenance = context(kind)
    if action == "seal":
        if os.environ["GITHUB_JOB"] != PRODUCER[kind]:
            raise ValueError("Unexpected producer")
        data = manifest(folder, kind, provenance)
        (folder / "manifest.json").write_bytes(data)
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            print("digest=" + hashlib.sha256(data).hexdigest(), file=out)
    elif action == "verify":
        verify(folder, kind, provenance, sys.argv[4])
    else:
        raise ValueError("Invalid transfer action")


if __name__ == "__main__":
    main()
