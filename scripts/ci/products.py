"""Describe exactly the trees offered for download. Flutter owns web/manifest.json."""
from collections import Counter
import hashlib
import json
import os
import re
from pathlib import Path
import struct
import subprocess
import sys
import zipfile

from engine_reference import android_reference, read_web_index
from transfer import context, digest, read_json

ABIS = {"armeabi-v7a", "arm64-v8a", "x86_64"}


CREDENTIAL_MARKERS = {
    "private-key-header": re.compile(rb"-----BEGIN (?:OPENSSH |RSA |EC |DSA |ENCRYPTED )?PRIVATE KEY-----"),
    "github-token": re.compile(rb"gh[pousr]_[A-Za-z0-9]{30,}"),
    # A provider's prefix in documentation or generated resources is not itself a token.
    "github-fine-grained-token": re.compile(rb"github_pat_[A-Za-z0-9_]{40,}"),
    "telegram-bot-token": re.compile(rb"[0-9]{6,12}:[A-Za-z0-9_-]{30,}"),
}


def check_content(data, location="payload", engine=None):
    safe_location = "".join(char if char in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789/_.-!"
                            else "?" for char in location[:180])
    if any(pattern.search(location.encode("utf-8", errors="replace")) for pattern in CREDENTIAL_MARKERS.values()):
        safe_location = "<redacted path>"
    for rule, pattern in CREDENTIAL_MARKERS.items():
        if pattern.search(data):
            if rule == "telegram-bot-token" and engine is not None and engine(location, data):
                print(f"Verified Flutter engine bytes for {safe_location} (Telegram pattern)")
                continue
            raise ValueError(f"Possible credential in product ({rule}, entry {safe_location})")


ELF_TARGETS = {"armeabi-v7a": (1, 40), "arm64-v8a": (2, 183), "x86_64": (2, 62)}


def native_library(data, abi):
    elf_class, machine = ELF_TARGETS[abi]
    header_size = 52 if elf_class == 1 else 64
    size_offset = 40 if elf_class == 1 else 52
    if (len(data) < header_size or data[:7] != b"\x7fELF" + bytes((elf_class, 1, 1))
            or struct.unpack_from("<HHI", data, 16) != (3, machine, 1)):
        raise ValueError(f"Incorrect ELF shared library for {abi}")
    phoff = struct.unpack_from("<I" if elf_class == 1 else "<Q", data, 28 if elf_class == 1 else 32)[0]
    ehsize, phentsize, phnum = struct.unpack_from("<HHH", data, size_offset)
    entry = struct.Struct("<IIIIIIII" if elf_class == 1 else "<IIQQQQQQ")
    if (ehsize != header_size or phentsize != entry.size or not 0 < phnum < 0xFFFF
            or phoff < header_size or phoff + phnum * phentsize > len(data)):
        raise ValueError(f"Invalid ELF program header table for {abi}")
    has_file_backed_load = False
    for segment in entry.iter_unpack(memoryview(data)[phoff:phoff + phnum * phentsize]):
        if elf_class == 1:
            kind, offset, virtual, _, file_size, memory_size, _, alignment = segment
        else:
            kind, _, offset, virtual, _, file_size, memory_size, alignment = segment
        if file_size and (offset > len(data) or file_size > len(data) - offset):
            raise ValueError(f"ELF segment outside file for {abi}")
        if kind == 1:  # PT_LOAD
            if (not memory_size or file_size > memory_size or virtual + memory_size > 1 << (32 * elf_class)
                    or alignment > 1 and (alignment & (alignment - 1) or (virtual - offset) % alignment)):
                raise ValueError(f"Invalid ELF load segment for {abi}")
            has_file_backed_load |= file_size > 0
    if not has_file_backed_load:
        raise ValueError(f"ELF has no file-backed load segment for {abi}")


def check_native_extraction(layout, native_methods):
    # aapt2 prints qualified attribute names and PrettyPrint renders compiled
    # booleans as true/false. A raw string is optional and is never authoritative.
    attributes = re.findall(r"^\s*A: (\S*?:extractNativeLibs(?:\([^)]*\))?)=(.*)$", layout, re.M)
    android = [value for name, value in attributes if name.startswith((
        "http://schemas.android.com/apk/res/android:", "android:",
    ))]
    if len(android) > 1:
        raise ValueError("Duplicate Android extractNativeLibs attribute")
    if not android:
        return
    value = re.fullmatch(r'(true|false)(?: \(Raw: "(true|false)"\))?', android[0])
    if not value or value[2] is not None and value[1] != value[2]:
        raise ValueError("Invalid compiled Android extractNativeLibs boolean")
    if value[1] == "false" and zipfile.ZIP_DEFLATED in native_methods:
        raise ValueError("Compressed JNI cannot be installed with android:extractNativeLibs=false")
    print(f"Android extractNativeLibs verified: {value[1]}")


def android_tools(path, sdk, keystore, native_methods):
    tools = sdk / "build-tools/36.0.0"
    badging = subprocess.check_output([tools / "aapt2", "dump", "badging", path], text=True)
    layout = subprocess.check_output(
        [tools / "aapt2", "dump", "xmltree", "--file", "AndroidManifest.xml", path], text=True)
    permissions = set(re.findall(r"^uses-permission[^:]*: name='([^']+)'", badging, re.M))
    if (not re.search(r"^package: name='eatland\.client'", badging, re.M)
            or not re.search(r"^launchable-activity: name='eatland\.client\.MainActivity'", badging, re.M)
            or "android.permission.INTERNET" not in permissions
            or permissions - {"android.permission.INTERNET", "eatland.client.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION"}
            or not re.search(r"^application-debuggable\s*$", badging, re.M)):
        raise ValueError("Unexpected Android manifest identity, permissions or variant")
    check_native_extraction(layout, native_methods)
    subprocess.run([tools / "zipalign", "-c", "-P", "16", "4", path], check=True)
    signed = subprocess.check_output([tools / "apksigner", "verify", "--print-certs", path], text=True)
    signers = re.findall(r"Signer #\d+ certificate SHA-256 digest: ([0-9a-f]{64})", signed)
    cert = subprocess.check_output(
        [Path(os.environ["JAVA_HOME"]) / "bin/keytool", "-exportcert", "-keystore", keystore,
         "-alias", "androiddebugkey", "-storepass", "android"])
    if signers != [hashlib.sha256(cert).hexdigest()]:
        raise ValueError("APK is not signed by the current debug build key")
    print("Android manifest, debug certificate and ZIP alignment verified")


def debug_keystore():
    path = os.environ.get("EATLAND_DEBUG_KEYSTORE")
    if not path or not Path(path).is_file():
        raise ValueError("Missing the debug keystore configured for the CI build")
    return Path(path)


def inspect_apk(path, expected, sdk=None, keystore=None, compressed=False, engine=None):
    packed, raw = Counter(), Counter()
    engines = set()
    native_methods = set()
    with zipfile.ZipFile(path) as apk:
        if len(set(apk.namelist())) != len(apk.namelist()):
            raise ValueError("Corrupt APK")
        if "AndroidManifest.xml" not in apk.namelist() or not apk.getinfo("AndroidManifest.xml").file_size:
            raise ValueError("Missing APK manifest")
        if "classes.dex" not in apk.namelist() or not apk.getinfo("classes.dex").file_size:
            raise ValueError("Missing primary DEX")
        for entry in apk.infolist():
            name = entry.filename
            parts = name.rstrip("/").split("/")
            if any(part in {"", ".", ".."} for part in parts) or "\\" in name:
                raise ValueError("Invalid APK path")
            data = apk.read(entry)
            check_content(data, name, engine)
            group = name.split("/")[0]
            if parts[0] == "lib" and not entry.is_dir():
                if len(parts) != 3 or parts[1] not in expected or not parts[2].endswith(".so"):
                    raise ValueError("Unexpected native library path or ABI")
                native_library(data, parts[1])
                native_methods.add(entry.compress_type)
                group = name
                if parts[2] == "libflutter.so":
                    engines.add(parts[1])
            elif name.endswith(".dex"):
                group = "DEX"
            elif "snapshot" in name or name.endswith("kernel_blob.bin"):
                group = name
            elif name.endswith((".ttf", ".otf")):
                group = "fonts"
            elif "debugsymbols" in name or name.endswith(".sym"):
                group = "symbols"
            packed[group] += entry.compress_size
            raw[group] += entry.file_size
    if engines != expected:
        raise ValueError(f"Unexpected Flutter ABI set {engines}")
    if native_methods - {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED} or len(native_methods) != 1:
        raise ValueError("Unexpected native compression method")
    if compressed and native_methods != {zipfile.ZIP_DEFLATED}:
        raise ValueError("Primary APK did not use the requested compressed JNI packaging")
    if sdk is not None:
        android_tools(path, sdk, keystore, native_methods)
    size = path.stat().st_size
    print(json.dumps(dict(apk=path.name, bytes=size, MB=size/1e6, MiB=size/2**20,
                          sha256=digest(path), packed=packed, expanded=raw,
                          overhead=size-sum(packed.values())), sort_keys=True))
    if size > 70000000:
        print("::warning::APK exceeds 70,000,000 bytes. Owner review required.")
    return size


def inventory(root, engine=None):
    files = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or path.suffix in {".pem", ".key", ".jks", ".keystore"} or path.name.startswith(".env"):
            raise ValueError("Forbidden product entry")
        if path.is_file():
            name = path.relative_to(root).as_posix()
            if path.suffix == ".jar":
                with zipfile.ZipFile(path) as jar:
                    for member in jar.infolist():
                        check_content(jar.read(member), f"{name}!{member.filename}")
            else:
                check_content(path.read_bytes(), name, engine)
            files[name] = dict(bytes=path.stat().st_size, sha256=digest(path))
    return files


def validate_payload(kind, root, files):
    if kind == "web":
        required = {"index.html", "main.dart.js", "flutter_bootstrap.js",
                    "canvaskit/canvaskit.js", "canvaskit/canvaskit.wasm"}
        if not any(name.startswith("assets/") and item["bytes"] > 0 for name, item in files.items()):
            raise ValueError("Missing assets")
        check = "Chromium 390 and 1280, Flutter 3.50.3 / Dart 3.14.3"
        guide = ("From this directory run python3 -m http.server 8000 --bind 127.0.0.1\n"
                 "Open http://localhost:8000/ with base href /. Rebuild for a subpath.\n"
                 "Static shell with no configured backend. Keep assets and canvaskit together.\n")
    elif kind == "telegram":
        required = {"bin/eatland-telegram", "bin/eatland-telegram.bat"}
        jars = [root / name for name in files if name.startswith("lib/") and name.endswith(".jar")]
        required_classes = {"eatland/telegram/MainKt.class", "eatland/sdk/apis/DefaultApi.class",
                            "kotlin/jvm/internal/Intrinsics.class", "okhttp3/OkHttpClient.class"}
        for path in jars:
            with zipfile.ZipFile(path) as jar:
                required_classes.difference_update(member.filename for member in jar.infolist() if member.file_size > 0)
        if required_classes:
            raise ValueError("Missing Telegram, generated SDK or JVM runtime classes")
        check = "installDist --check, Temurin 21.0.13.1+2 / Kotlin 2.4.21 / Gradle 8.14.4"
        guide = ("Java 21. Run sh bin/eatland-telegram --check or bin\\eatland-telegram.bat --check.\n"
                 "Offline configuration check only. No live bot or token required.\n")
    else:
        raise ValueError("Unknown downloadable product kind")
    if any(not files.get(name, {}).get("bytes") for name in required):
        raise ValueError("Missing or empty required product file")
    return check, guide + "See EatLand.json for SHA-256 per build file. Require a successful complete job.\n"


def product_manifest(provenance, check, files):
    return dict(provenance, check=check, files=files, bytes=sum(item["bytes"] for item in files.values()))


def package(kind, root, engine=None, *, provenance=None):
    files = inventory(root, engine)
    if {"EatLand.txt", "EatLand.json"} & files.keys():
        raise ValueError("Existing product metadata")
    check, guide = validate_payload(kind, root, files)
    guide_file = root / "EatLand.txt"
    with guide_file.open("x", encoding="utf-8") as out:
        out.write(guide)
    files["EatLand.txt"] = dict(bytes=guide_file.stat().st_size, sha256=digest(guide_file))
    record = product_manifest(context(kind) if provenance is None else provenance, check, files)
    print(kind, "payload bytes", record["bytes"])
    with (root / "EatLand.json").open("x", encoding="utf-8") as out:
        json.dump(record, out, sort_keys=True, indent=2)


def verify_product(kind, root, provenance=None, engine=None):
    files = inventory(root, engine)
    if not {"EatLand.json", "EatLand.txt"} <= files.keys():
        raise ValueError("Missing product manifest or guide")
    del files["EatLand.json"]
    check, guide = validate_payload(kind, root, files)
    if (root / "EatLand.txt").read_bytes() != guide.encode("utf-8"):
        raise ValueError("Wrong launch guide")
    expected = product_manifest(context(kind) if provenance is None else provenance, check, files)
    record = read_json(root / "EatLand.json")
    # JSON comparison distinguishes booleans and floating-point sizes from integers.
    if json.dumps(record, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError("Invalid product manifest or files changed after packaging")


if __name__ == "__main__":
    kind, folder, *abi = sys.argv[1:]
    if kind == "apk":
        compressed = "--require-compressed" in abi
        expected = set(abi) - {"--require-compressed"}
        sdk = Path(os.environ["ANDROID_HOME"])
        gradle_home = Path(os.environ.get("GRADLE_USER_HOME", Path.home() / ".gradle"))
        size = inspect_apk(Path(folder), expected or ABIS, sdk, debug_keystore(),
                           compressed, android_reference(gradle_home, sdk))
        if not expected:
            with zipfile.ZipFile(folder) as apk:
                for abi in ABIS:
                    if f"lib/{abi}/libsqlcipher.so" not in apk.namelist():
                        raise ValueError(f"Missing SQLCipher for {abi}")
            if size > 90_000_000:
                raise ValueError("Universal debug APK exceeds approved SQLCipher limit")
    else:
        engine = None
        if kind == "web" and os.environ.get("GITHUB_JOB") == "web":
            engine = read_web_index(Path(os.environ["RUNNER_TEMP"]) / "eatland-web-engine.json")
        if abi == ["--verify"]:
            verify_product(kind, Path(folder), engine=engine)
        elif not abi:
            package(kind, Path(folder), engine=engine)
        else:
            sys.exit(2)
