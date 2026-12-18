"""Reconstruct only pinned Gradle artifact files from a quarantined content store."""
import hashlib
import os
from pathlib import Path
import shutil
import sys
from xml.etree import ElementTree

from transfer import digest


def guard():
    if any(name in os.environ for name in ("EATLAND_SIGNING_BUNDLE_V1", "MOON_SIGNING_BUNDLE_V1")):
        raise ValueError("Signing bindings forbidden")


def key(lane, platform, inputs):
    return f"eatland-v1-{platform}-{lane}-{inputs}"


def copy_checked(source, target, expected):
    if source.is_symlink() or not source.is_file() or digest(source) != expected:
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    if digest(target) != expected:
        raise ValueError("Artifact changed during copy")
    return True


def exact_scope(lane, inputs, requested, restored):
    expected = key(lane, "Linux-X64", inputs)
    if not inputs or requested != expected:
        raise ValueError("Invalid cache scope")
    return restored == expected


def modules(lane, action, archive, home):
    project = "apps/telegram" if lane == "telegram" else "apps/eatland/android"
    metadata = ElementTree.parse(Path(project) / "gradle/verification-metadata.xml")
    store = home / "caches/modules-2/files-2.1"
    count = 0
    for component in metadata.findall(".//{*}component"):
        group = [component.attrib[field] for field in ("group", "name", "version")]
        for item in component.findall("{*}artifact"):
            name = item.attrib["name"]
            if any(part in ("", ".", "..") or "/" in part for part in group + [name]):
                raise ValueError("Invalid Maven path")
            for checksum in item.findall("{*}sha256"):
                expected = checksum.attrib["value"]
                if len(expected) != 64 or set(expected) - set("0123456789abcdef"):
                    raise ValueError("Invalid Maven digest")
                blob = archive / "modules" / expected
                directory = store.joinpath(*group)
                if action == "restore":
                    if blob.is_file() and not blob.is_symlink() and digest(blob) == expected:
                        with blob.open("rb") as stream:
                            sha1 = hashlib.file_digest(stream, "sha1").hexdigest()
                        count += copy_checked(blob, directory / sha1 / name, expected)
                else:
                    for source in directory.glob("*/" + name):
                        count += copy_checked(source, blob, expected)
    print(action, count, "verified Maven artifacts")


if __name__ == "__main__":
    guard()
    lane, action = sys.argv[1:]
    archive = Path(os.environ["RUNNER_TEMP"]) / "archives"
    archive.mkdir(exist_ok=True)
    if action == "restore":
        inputs = os.environ["INPUT_HASH"]
        if not exact_scope(lane, inputs, os.environ["CACHE_KEY"], os.environ.get("RESTORED_KEY")):
            shutil.rmtree(archive)
            archive.mkdir()
        if any(p.is_symlink() for p in archive.rglob("*")):
            raise ValueError("Cache links forbidden")
    if os.environ.get("PROFILE") != "tools" and lane in ("android", "telegram"):
        modules(lane, action, archive, Path.home() / ".gradle")
