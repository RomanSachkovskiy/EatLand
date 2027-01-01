"""Materialize only the requested Git tree and build one unsigned universal release."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import release

BASE = "58495b7b2bde64e96c29a364e39489e2ec976804"
BASE_TREE = "a5771acf5de2c5054802e93f5b7b28564c75ee4f"


def tools():
    return Path(os.environ["ANDROID_HOME"]).resolve() / "build-tools/36.0.0"


def isolated():
    release.require(not any(k in os.environ for k in (
        "EATLAND_SIGNING_BUNDLE_V1", "MOON_SIGNING_BUNDLE_V1", "EATLAND_DEBUG_KEYSTORE",
    )))
    release.require(os.environ.get("GITHUB_EVENT_NAME") not in
                    {"pull_request", "pull_request_target"})
    release.require(not os.path.lexists(release.VAULT))
    # The generator runs under a new cwd. Reject ambiguous paths before building.
    for name in ("ANDROID_HOME", "EATLAND_GENERATOR_JAR"):
        path = Path(os.environ[name])
        release.require(path.is_absolute() and path.exists())
    release.require(not any(k.startswith("ORG_GRADLE_PROJECT_") for k in os.environ))


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", *args])


def materialize(tree, root):
    release.require(git("cat-file", "-t", tree) == b"tree\n")
    for entry in git("ls-tree", "-r", "-z", tree).split(b"\0")[:-1]:
        detail, name = entry.split(b"\t", 1)
        mode, kind, oid = detail.split()
        path = root / name.decode()
        release.require(kind == b"blob" and mode in (b"100644", b"100755"))
        release.require(path.resolve().is_relative_to(root) and ".git" not in path.parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as file:
            file.write(git("cat-file", "blob", oid))
        path.chmod(0o755 if mode == b"100755" else 0o644)


def build(tree, code, output):
    isolated()
    release.require(len(tree) == 40 and all(c in "0123456789abcdef" for c in tree))
    release.number(str(code))
    with tempfile.TemporaryDirectory() as work:
        root = Path(work).resolve()
        materialize(tree, root)
        sdk = root / "packages/sdk-dart"
        app = root / "apps/eatland"

        def run(folder, *command):
            subprocess.run(command, cwd=folder, check=True, timeout=1800)

        run(root, "scripts/generate-sdks")
        shutil.copyfile(root / "scripts/locks/sdk-dart.pubspec.lock", sdk / "pubspec.lock")
        run(sdk, "dart", "pub", "get", "--enforce-lockfile", "--offline")
        run(sdk, "dart", "run", "build_runner", "build")
        run(app, "flutter", "pub", "get", "--enforce-lockfile", "--offline")
        run(app, "flutter", "build", "apk", "--release", "--no-pub",
            f"--build-number={code}", "--dart-define=EATLAND_API_ORIGIN=")
        outputs = app / "build/app/outputs"
        # AGP and Flutter can expose the same universal output at two paths.
        copies = list((outputs / "apk/release").glob("*.apk"))
        copies.extend((outputs / "flutter-apk").glob("*.apk"))
        release.require(copies and all(p.is_file() and not p.is_symlink() for p in copies))
        release.require(len({release.digest(p) for p in copies}) == 1)
        apk = copies[0]
        release.inspect(apk, code, tools())
        with output.open("xb") as dest, apk.open("rb") as src:
            shutil.copyfileobj(src, dest)
        release.require(release.digest(apk) == release.digest(output))
        print("UNSIGNED", tree, code, release.digest(output), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("tree")
    parser.add_argument("ticket", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    ticket = args.ticket.read_text("ascii")
    release.require(ticket.endswith("\n"))
    code = release.number(ticket[:-1])
    release.require(code >= 3)
    build(args.tree, code, args.output)
