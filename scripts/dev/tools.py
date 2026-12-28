"""Install individually sealed, reviewed Linux toolchains in a private cache."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
from download import download
from engine_reference import FLUTTER_ARCHIVE_SHA256, NDK, web_index
from transfer import digest

CACHE = Path(os.environ.get("EATLAND_CACHE", Path.home() / ".cache/eatland/linux-x86_64"))
SDK = CACHE / "android"
GOOGLE = "https://dl.google.com/android/repository/"


def pins():
    # Keep the reviewed CI inputs authoritative. Fail closed on format changes.
    setup = Path("scripts/setup-ci").read_text()
    workflow = Path(".github/workflows/checks.yml").read_text()
    runtime = Path("scripts/ci/android-runtime-tools.sh").read_text()
    android = Path("scripts/ci/android-tools.sh").read_text()
    ndk = Path("scripts/ci/ndk.sh").read_text()
    values = {}
    for key, name in (("flutter", "flutter"), ("java", "java"), ("generator", "openapi-generator.jar")):
        block = setup.split("\n  " + key + ")\n", 1)[1].split(";;", 1)[0]
        url = re.search(r'download (https://\S+)', block)[1]
        sha = FLUTTER_ARCHIVE_SHA256 if key == "flutter" else re.search(r'\b[a-f0-9]{64}\b', block)[0]
        if key == "flutter" and sha not in workflow:
            raise ValueError("Flutter pin disagreement")
        values[key] = (url, sha, CACHE / name)
    for name, dest in re.findall(r'install_package (\S+) \w+ "\$root/(.*?)"', android):
        sha = re.search(r'([a-f0-9]{64})  ' + re.escape(name) + '$', workflow, re.M)[1]
        values[dest.split("/")[0]] = (GOOGLE + name, sha, SDK / dest)
    for name, dest, sha in re.findall(r'install_archive (\S+) \w+ \S+ "\$root/(.*?)" (\w+)', runtime):
        values[dest.split("/")[0]] = (GOOGLE + name, sha, SDK / dest)
    values["ndk"] = (re.search(r'https://\S+zip', ndk)[0],
                     re.search(r'^sha256=(\w+)', ndk, re.M)[1], SDK / "ndk" / NDK)
    if len(values) != 10 or not all(re.fullmatch('[a-f0-9]{64}', v[1]) for v in values.values()):
        raise ValueError("Review updated CI archive pins")
    return values


def archive(url, sha):
    folder = CACHE / "archives"
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / sha
    if file.is_symlink():
        raise ValueError("Unexpected archive link")
    if not file.exists() or digest(file) != sha:
        if "storage.googleapis.com/" in url:
            subprocess.run([sys.executable, "scripts/ci/flutter-release.py", "--expect", sha], check=True)
        download(url, file, sha)
    return file


def seal(root):
    h = hashlib.sha256()
    for path in sorted(root.rglob("*")) if root.is_dir() else [root]:
        rel = path.relative_to(root)
        if ".git" in rel.parts or rel.name in {"lockfile", ".last_update_check", "analytics.json"}:
            continue
        if rel == Path("package.xml") and root.is_relative_to(SDK) and root.name != "emulator":
            continue
        if path.is_symlink():
            value = os.readlink(path)
        elif path.is_file():
            value = digest(path)
        else:
            continue
        h.update(json.dumps([str(rel), path.lstat().st_mode & 0o111, value]).encode())
    return h.hexdigest()


def ready(key, sha, dest):
    stamp = CACHE / (key + ".seal")
    return (stamp.is_file() and dest.exists() and not dest.is_symlink()
            and stamp.read_text() == sha + " " + seal(dest))


def install(key, url, sha, dest):
    if ready(key, sha, dest):
        print("Reused", key)
        return
    file = archive(url, sha)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        if key == "generator":
            src = Path(tmp) / dest.name
            shutil.copyfile(file, src)
        else:
            command = (["unzip", "-q", file, "-d", tmp] if url.endswith(".zip")
                       else ["tar", "-xf", file, "-C", tmp])
            subprocess.run(command, check=True)
            src, = Path(tmp).iterdir()
            if key == "flutter":
                index = web_index(src / "bin/cache/flutter_web_sdk")
                if not index:
                    raise ValueError("Missing web engine")
                (CACHE / "web.json").write_text(json.dumps(index))
            if key == "emulator" and not (src / "package.xml").exists():
                runtime = Path("scripts/ci/android-runtime-tools.sh").read_text()
                (src / "package.xml").write_text(runtime.split("<<'XML'\n")[1].split("\nXML")[0])
        if dest.exists() or dest.is_symlink():
            dest.rename(CACHE / ("quarantine-" + key + "-" + uuid.uuid4().hex))
        src.rename(dest)
        if key == "flutter":
            subprocess.run([dest / "bin/flutter", "precache", "--android", "--web"], check=True)
        (CACHE / (key + ".seal")).write_text(sha + " " + seal(dest))


if __name__ == "__main__":
    if any(k in os.environ for k in ("EATLAND_SIGNING_BUNDLE_V1", "MOON_SIGNING_BUNDLE_V1")):
        sys.exit("Signing binding prohibited")
    failures = []
    for key, spec in pins().items():
        if key in {"emulator", "system-images"} and "--runtime" not in sys.argv:
            continue
        try:
            install(key, *spec)
        except Exception as error:
            print(key, type(error).__name__, file=sys.stderr)
            failures.append(key)
    if failures:
        sys.exit("Unavailable: " + ", ".join(failures))
