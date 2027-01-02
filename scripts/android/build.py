"""Materialize only the requested Git tree and build one unsigned universal release."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import lint_policy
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
    protected = {}
    for entry in git("ls-tree", "-r", "-z", tree).split(b"\0")[:-1]:
        detail, name = entry.split(b"\t", 1)
        mode, kind, oid = detail.split()
        path = root / name.decode()
        release.require(kind == b"blob" and mode in (b"100644", b"100755"))
        release.require(path.resolve().is_relative_to(root) and ".git" not in path.parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        content = git("cat-file", "blob", oid)
        with path.open("xb") as file:
            file.write(content)
        path.chmod(0o755 if mode == b"100755" else 0o644)
        if name.startswith((b"apps/eatland/", b"scripts/locks/")):
            protected[path] = hashlib.sha256(content).hexdigest()
    unchanged(protected)
    return protected


def check_original(tree, root):
    # Pre-warm only. No overlay is permitted during classpath resolution.
    protected = {}
    for entry in git("ls-tree", "-r", "-z", tree, "--", "apps/eatland", "scripts/locks").split(b"\0")[:-1]:
        detail, name = entry.split(b"\t", 1)
        blob = git("cat-file", "blob", detail.split()[2])
        protected[root / name.decode()] = hashlib.sha256(blob).hexdigest()
    release.require(protected[root / lint_policy.METADATA] == lint_policy.ORIGINAL)
    unchanged(protected)


def unchanged(protected):
    for path, digest in protected.items():
        release.require(path.is_file() and path.resolve() == path and path.stat().st_nlink == 1
                        and release.digest(path) == digest)


# Emit only literals. Never interpolate tool output, paths, or exception messages.
TASKS = (
    "assembleRelease", "compileFlutterBuildRelease", "compileReleaseKotlin",
    "compileReleaseJavaWithJavac", "minifyReleaseWithR8", "shrinkReleaseRes",
    "lintVitalAnalyzeRelease", "lintVitalReportRelease", "lintVitalRelease",
    "generateReleaseLintVitalReportModel", "mergeReleaseNativeLibs",
    "processReleaseResources", "checkReleaseAarMetadata", "packageRelease",
    "mergeReleaseResources", "stripReleaseDebugSymbols", "mergeExtDexRelease",
)
HINTS = {
    "verification": rb"dependency verification failed|checksum verification|failed to verify|verification metadata",
    "checksum": rb"checksum is missing|checksum is not present|expected a 'sha256'|checksum mismatch",
    "locks": rb"lock state|dependency lock|lockfile|locked version|lock mode is strict",
    "lint-runtime": rb"lint-gradle|lintClassPath|lint[-_]?cli\b",
    "lint": rb"lintVital|lint-gradle|com\.android\.tools\.lint|lintClassPath",
    "r8": rb"missing classes detected while running r8|com\.android\.tools\.r8|error: r8",
    "missing-class": rb"missing class |missing_rules\.txt",
    "play-core": rb"missing class com\.google\.android\.play\.core\.",
    "detached-config": rb"detachedConfiguration[0-9]+",
    "release-classpath": rb"release(?:Runtime|Compile)Classpath",
    "kotlin-compiler": rb"kotlinCompilerClasspath|kotlinCompilerPluginClasspath|kotlin compilation error",
    "aapt2": rb"android resource linking failed|aapt2.{0,120}error:",
    "resolution": rb"could not resolve|could not find |could not download",
    "offline": rb"not available offline|not in cache|no cached version|version solving failed",
    "network": rb"unknownhostexception|connection reset|read timed out|too many requests|http 429",
    "disk": rb"no space left|disk quota",
    "memory": rb"outofmemoryerror|java heap space|gc overhead limit",
    "daemon": rb"daemon disappeared|daemon has disappeared",
    "filesystem": rb"permission denied|no such file or directory|file name too long|failed to create directory",
    "flutter-aot": rb"(?:aot_android|gen_snapshot|kernel_snapshot).{0,180}failed",
    "apk-output": rb"failed to produce an \.apk|could not find the generated apk",
}


def hints(output):
    output = re.sub(rb"\x1b\[[0-9;]*m", b"", output)
    found = False
    for task in TASKS:
        path = rb"(?::app:)?" + task.encode()
        if re.search(rb"(?:Execution failed for task '|dependencies of task ')" + path + rb"'"
                     rb"|> Task " + path + rb" FAILED\b", output):
            found = True
            yield "task=" + task
    if not found and re.search(rb"Execution failed for task |dependencies of task |Gradle task .{0,100} failed", output):
        yield "task=unidentified"
    for label, pattern in HINTS.items():
        if re.search(pattern, output, re.I):
            yield "hint=" + label


def run(folder, step, *command):
    print("BUILD", step, flush=True)
    try:
        # Keep child output out of the workflow protocol, including forged milestones.
        subprocess.run(command, cwd=folder, check=True, timeout=1800,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        print("BUILD", "timeout" if isinstance(error, subprocess.TimeoutExpired) else
              "signal" if error.returncode < 0 else "exit", flush=True)
        for hint in hints(error.output or b""):
            print("BUILD", hint, flush=True)
        raise
    except OSError:
        print("BUILD launch-error", flush=True)
        raise


def build(tree, code, output):
    isolated()
    release.require(len(tree) == 40 and all(c in "0123456789abcdef" for c in tree))
    release.number(str(code))
    with tempfile.TemporaryDirectory() as work:
        root = Path(work).resolve()
        print("BUILD materialize", flush=True)
        protected = materialize(tree, root)
        metadata = root / lint_policy.METADATA
        release.require(protected[metadata] == lint_policy.ORIGINAL)
        print("BUILD lint-preflight", flush=True)
        lint_policy.install(root)
        protected[metadata] = lint_policy.EFFECTIVE
        unchanged(protected)
        sdk = root / "packages/sdk-dart"
        app = root / "apps/eatland"

        run(root, "generate-sdks", "scripts/generate-sdks")
        print("BUILD sdk-lock", flush=True)
        shutil.copyfile(root / "scripts/locks/sdk-dart.pubspec.lock", sdk / "pubspec.lock")
        run(sdk, "sdk-pub-offline", "dart", "pub", "get", "--enforce-lockfile", "--offline")
        run(sdk, "build-runner", "dart", "run", "build_runner", "build")
        run(app, "app-pub-offline", "flutter", "pub", "get", "--enforce-lockfile", "--offline")
        generated_lock = sdk / "pubspec.lock"
        protected[generated_lock] = protected[root / "scripts/locks/sdk-dart.pubspec.lock"]
        unchanged(protected)
        try:
            run(app, "flutter-assembleRelease", "flutter", "build", "apk", "--release", "--no-pub",
                f"--build-number={code}", "--dart-define=EATLAND_API_ORIGIN=")
        finally:
            unchanged(protected)
            release.require(git("cat-file", "-t", tree) == b"tree\n")
        print("BUILD locate-apk", flush=True)
        outputs = app / "build/app/outputs"
        # AGP and Flutter can expose the same universal output at two paths.
        copies = list((outputs / "apk/release").glob("*.apk"))
        copies.extend((outputs / "flutter-apk").glob("*.apk"))
        release.require(copies and all(p.is_file() and not p.is_symlink() for p in copies))
        release.require(len({release.digest(p) for p in copies}) == 1)
        apk = copies[0]
        print("BUILD inspect-apk", flush=True)
        release.inspect(apk, code, tools())
        print("BUILD copy-apk", flush=True)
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
