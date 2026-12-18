"""Recognize unchanged Flutter engine binaries from independently verified inputs."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tarfile
import tempfile
from xml.etree import ElementTree
import zipfile

from transfer import digest, read_json

ENGINE = "1.0.0-95122026668d749d712dbdb069255e7385e5029f"
FLUTTER_ARCHIVE_SHA256 = "2e33e549e2dc61593bad95296ca55da2bae072c2d84e9c010d80a982037364ce"
NDK = "28.2.13676358"
LIBRARIES = {
    "armeabi-v7a": "armeabi_v7a_debug",
    "arm64-v8a": "arm64_v8a_debug",
    "x86_64": "x86_64_debug",
}
METADATA = Path(__file__).resolve().parents[2] / "apps/eatland/android/gradle/verification-metadata.xml"


def web_path(path):
    name = PurePosixPath(path)
    return (len(name.parts) > 1 and name.parts[0] == "canvaskit"
            and name.suffix == ".wasm" and ".." not in name.parts)


def web_index(sdk):
    root = sdk / "canvaskit"
    return {path.relative_to(sdk).as_posix(): digest(path)
            for path in root.rglob("*.wasm") if path.is_file() and not path.is_symlink()}


def web_archive_index(archive):
    if digest(archive) != FLUTTER_ARCHIVE_SHA256:
        raise ValueError("Wrong official Flutter SDK archive SHA-256")
    prefix = "flutter/bin/cache/flutter_web_sdk/"
    index = {}
    with tarfile.open(archive, "r|xz") as tar:
        for entry in tar:
            if not entry.name.startswith(prefix):
                continue
            name = entry.name.removeprefix(prefix)
            if entry.isfile() and web_path(name):
                if name in index:
                    raise ValueError("Duplicate CanvasKit module in SDK archive")
                with tar.extractfile(entry) as stream:
                    index[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    return index


def web_reference(index):
    def matches(name, data):
        return web_path(name) and index.get(name) == hashlib.sha256(data).hexdigest()

    return matches


def android_reference(gradle_home, sdk=None, metadata=METADATA):
    def matches(name, data):
        parts = name.split("/")
        if len(parts) != 3 or parts[0] != "lib" or parts[2] != "libflutter.so":
            return False
        abi = parts[1]
        component = LIBRARIES.get(abi)
        if not component:
            return False
        filename = f"{component}-{ENGINE}.jar"
        root = ElementTree.parse(metadata).getroot()
        query = (f".//{{*}}component[@group='io.flutter'][@name='{component}'][@version='{ENGINE}']"
                 f"/{{*}}artifact[@name='{filename}']/{{*}}sha256")
        pins = {item.attrib["value"] for item in root.findall(query)}
        if not pins:
            return False
        files = gradle_home / "caches/modules-2/files-2.1/io.flutter" / component / ENGINE
        for jar in sorted(files.glob(f"*/{filename}")):
            if jar.is_symlink() or not jar.is_file() or digest(jar) not in pins:
                continue
            with zipfile.ZipFile(jar) as archive:
                names = {name, f"jni/{abi}/libflutter.so"}
                entries = [item for item in archive.infolist() if item.filename in names]
                if len(entries) != 1:
                    return False
                original = archive.read(entries[0])
            if original == data:
                return True
            if sdk is None:
                return False
            # AGP can strip the verified input during APK packaging. Reproduce
            # that transformation with the same verified CI NDK.
            prefix = sdk / "ndk" / NDK / "toolchains/llvm/prebuilt/linux-x86_64/bin"
            with tempfile.TemporaryDirectory() as work:
                source, result = Path(work) / "libflutter.so", Path(work) / "stripped.so"
                source.write_bytes(original)
                subprocess.run([prefix / "llvm-strip", "--strip-unneeded", "-o", result, source],
                               timeout=20, check=True)
                return result.read_bytes() == data
        return False

    return matches


def read_web_index(path):
    return web_reference(read_json(path))


if __name__ == "__main__":
    action, source = sys.argv[1:]
    if action != "web-index":
        sys.exit(2)
    print(json.dumps(web_index(Path(source)), sort_keys=True))
