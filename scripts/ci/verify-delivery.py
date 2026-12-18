"""Independently verify downloaded Android, Web, Telegram and CI evidence ZIPs."""
import argparse
from pathlib import Path
import re
import shutil
import stat
import tempfile
import zipfile

from engine_reference import android_reference, web_archive_index, web_reference
from gate import evidence
from products import ABIS, inspect_apk, verify_product
from transfer import apk_name, digest, provenance, verify


def unpack(archive, target, checksum):
    if digest(archive) != checksum:
        raise ValueError("Wrong artifact archive SHA-256")
    with zipfile.ZipFile(archive) as source:
        entries = source.infolist()
        if len({item.filename for item in entries}) != len(entries):
            raise ValueError("Duplicate archive entry")
        for entry in entries:
            name = entry.filename.rstrip("/")
            path = Path(name)
            mode = stat.S_IFMT(entry.external_attr >> 16)
            if (not name or name == "." or path.is_absolute() or ".." in path.parts
                    or path.as_posix() != name or re.search(r"[\\\x00-\x1f\x7f]", name)
                    or mode not in {0, stat.S_IFDIR, stat.S_IFREG}):
                raise ValueError("Unexpected archive path or file type")
            destination = target / path
            if entry.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                with source.open(entry) as stream, destination.open("xb") as out:
                    shutil.copyfileobj(stream, out)


BINDING_FIELDS = ("repository", "ref", "branch", "workflow_ref", "sha", "tree", "run_id", "run_attempt")


def verify_android(folder, binding, engine=None):
    expected = provenance("apk", binding)
    seal = digest(folder / "manifest.json")
    verify(folder, "apk", expected, seal)
    size = inspect_apk(folder / apk_name(expected), ABIS, compressed=True, engine=engine)
    return expected, seal, size


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("android", "web", "telegram", "evidence"):
        parser.add_argument("--" + name, required=True, nargs=2, metavar=("ZIP", "SHA256"))
    for name in (*BINDING_FIELDS, "event"):
        parser.add_argument("--" + name.replace("_", "-"), required=True)
    parser.add_argument("--android-id", required=True, help="Producer APK artifact ID")
    parser.add_argument("--flutter-sdk-archive", type=Path, help="Pinned official Flutter SDK archive")
    parser.add_argument("--gradle-home", type=Path, default=Path.home() / ".gradle",
                        help="Cache containing SHA-256-pinned Flutter engine JARs")
    parser.add_argument("--android-sdk", type=Path, help="SDK with verified CI NDK to reproduce symbol stripping")
    for name in ("android", "telegram", "pub"):
        parser.add_argument("--" + name + "-graph", required=True, help="Producer graph manifest SHA-256")
    args = parser.parse_args()
    binding = {key: getattr(args, key) for key in BINDING_FIELDS}
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        for name in ("android", "web", "telegram", "evidence"):
            path, checksum = getattr(args, name)
            unpack(Path(path), root / name, checksum)
        android, sealed, size = verify_android(root / "android", binding, android_reference(args.gradle_home, args.android_sdk))
        seals = {kind: getattr(args, kind + "_graph") for kind in ("android", "telegram", "pub")}
        if evidence(root / "evidence", android, sealed, seals, args.event,
                    dict(id=args.android_id, sha256=args.android[1])) != size:
            raise ValueError("APK size differs from runtime evidence")
        engine = web_reference(web_archive_index(args.flutter_sdk_archive)) if args.flutter_sdk_archive else None
        verify_product("web", root / "web", provenance("web", binding), engine)
        verify_product("telegram", root / "telegram", provenance("telegram", binding))
        print("All four downloaded ZIPs match the checksums and this CI run.")
        if size > 70_000_000:
            print("PARTIAL — real universal APK exceeds 70,000,000 bytes.")


if __name__ == "__main__":
    main()
