"""Offline release station. Install this reviewed file alone, outside the build host."""
import argparse
import fcntl
import getpass
import hashlib
import os
from pathlib import Path
import re
import resource
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import warnings
import zipfile

PACKAGE = "eatland.client"
LIMIT = 2_100_000_000
VAULT = Path.home() / ".eatland-android"
TOOLS = Path("/opt/android-sdk/build-tools/36.0.0")
ALIAS = "eatland-update"


def require(ok):
    if not ok:
        raise ValueError("release condition not met")


def guard(environment):
    require(not any(k in environment for k in (
        "CI", "GITHUB_ACTIONS", "GITHUB_EVENT_NAME", "EATLAND_SIGNING_BUNDLE_V1",
        "MOON_SIGNING_BUNDLE_V1", "EATLAND_DEBUG_KEYSTORE", "JENKINS_URL",
    )))


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def number(value):
    require(re.fullmatch(r"[1-9][0-9]{0,9}", value))
    code = int(value)
    require(code <= LIMIT)
    return code


def next_code(last):
    # Existing debug builds used 2. Never infer a floor from a missing file.
    require(2 <= last < LIMIT)
    return last + 1


def private(path, directory=False):
    st = path.lstat()
    require(path.resolve(strict=True) == path and st.st_uid == os.getuid())
    require(stat.S_IMODE(st.st_mode) == (0o700 if directory else 0o600))
    require(stat.S_ISDIR(st.st_mode) if directory else
            stat.S_ISREG(st.st_mode) and st.st_nlink == 1)


def policy(root):
    private(root, True)
    private(root / "outbox", True)
    for name in ("pin.sha256", "last-code", "update.p12"):
        private(root / name)
    pin = (root / "pin.sha256").read_text("ascii")
    require(re.fullmatch(r"[0-9a-f]{64}\n", pin))
    last = (root / "last-code").read_text("ascii")
    require(last.endswith("\n"))
    code = next_code(number(last[:-1]))
    for apk in (root / "outbox").iterdir():
        require(re.fullmatch(r"EatLand-[0-9]+\.apk", apk.name))
        require(number(apk.stem.removeprefix("EatLand-")) < code)
    return pin[:-1], code


def tool(args, payload=b""):
    # No inherited Java options, build variables, password arguments or console output.
    return subprocess.run(
        args, check=True, input=payload, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"},
        cwd="/", timeout=180,
    ).stdout


def identity(badging, xml, code):
    matches = re.findall(r"^package: name='([^']+)' versionCode='([^']+)'", badging, re.M)
    require(matches == [(PACKAGE, str(number(str(code))))])
    require(re.search(r"^launchable-activity: name='eatland\.client\.MainActivity'", badging, re.M))
    require("application-debuggable" not in badging and " split='" not in badging)
    require("E: application" in xml)
    require(not re.search(r"\b(?:debuggable|testOnly|versionCodeMajor|sharedUserId)\b", xml))
    require("0x0101000f" not in xml.lower())  # android.R.attr.debuggable


def inspect(apk, code, tools, unsigned=True):
    with zipfile.ZipFile(apk) as archive:
        names = archive.namelist()
        require(len(names) == len(set(names)))
        require({"classes.dex", "AndroidManifest.xml"} <= set(names))
        for abi in ("arm64-v8a", "armeabi-v7a", "x86_64"):
            for lib in ("app", "flutter", "sqlcipher"):
                require(f"lib/{abi}/lib{lib}.so" in names)
        require(not any(n.endswith("kernel_blob.bin") for n in names))
        if unsigned:
            require(not any(re.match(r"(?i)^META-INF/.*\.(RSA|DSA|EC|SF)$", n) for n in names))
            with apk.open("rb") as stream:
                stream.seek(archive.start_dir - 16)
                require(stream.read(16) != b"APK Sig Block 42")
    badging = tool([tools / "aapt2", "dump", "badging", apk]).decode()
    xml = tool([tools / "aapt2", "dump", "xmltree", "--file", "AndroidManifest.xml", apk]).decode()
    identity(badging, xml, code)
    tool([tools / "zipalign", "-c", "-P", "16", "4", apk])


# No parsing of localized keytool output. The private key never leaves the JDK.
# Run this fixed source with a clean environment, not a class from the build.
CHECK_SOURCE = """
import java.io.*;
import java.nio.file.*;
import java.security.*;
import java.security.cert.X509Certificate;
import java.security.interfaces.*;
import java.util.*;

class CheckStore {
    public static void main(String[] args) throws Exception {
        char[] pass = new BufferedReader(new InputStreamReader(System.in, "US-ASCII"))
            .readLine().toCharArray();
        try (InputStream input = Files.newInputStream(Path.of(args[0]))) {
            KeyStore store = KeyStore.getInstance("PKCS12");
            store.load(input, pass);
            if (store.size() != 1 || !store.isKeyEntry(args[1])) throw new IOException();
            Key key = store.getKey(args[1], pass);
            X509Certificate cert = (X509Certificate)store.getCertificate(args[1]);
            PublicKey pub = cert.getPublicKey();
            if (!(key instanceof PrivateKey) || !pub.getAlgorithm().equals(key.getAlgorithm())
                || cert.getSubjectX500Principal().getName().contains("Android Debug"))
                throw new IOException();
            if (key instanceof RSAPrivateCrtKey rsa) {
                RSAPublicKey pk = (RSAPublicKey)pub;
                if (!rsa.getModulus().equals(pk.getModulus())
                    || !rsa.getPublicExponent().equals(pk.getPublicExponent())) throw new IOException();
            }
            cert.checkValidity();
            byte[] fingerprint = MessageDigest.getInstance("SHA-256").digest(cert.getEncoded());
            System.out.println(HexFormat.of().formatHex(fingerprint) + " "
                + cert.getNotBefore().toInstant().getEpochSecond() + " "
                + cert.getNotAfter().toInstant().getEpochSecond());
        } finally {
            Arrays.fill(pass, (char)0);
        }
    }
}
"""

DAY = 86400
MIN_LIFETIME = 25 * 365 * DAY
MIN_REMAINING = 365 * DAY


def validate_dates(start, end, now):
    require(start <= now < end)
    require(end - start >= MIN_LIFETIME and end - now >= MIN_REMAINING)


def certificate(store, password):
    private(store)
    with tempfile.TemporaryDirectory(dir=store.parent) as tmp:
        probe = Path(tmp) / "CheckStore.java"
        probe.write_text(CHECK_SOURCE, encoding="ascii")
        output = tool(["java", probe, store, ALIAS], password + b"\n")
    match = re.fullmatch(rb"([0-9a-f]{64}) ([0-9]+) ([0-9]+)\r?\n", output)
    require(match)
    validate_dates(int(match[2]), int(match[3]), time.time())
    return match[1].decode("ascii")


def prompt():
    require(sys.stdin.isatty())
    warnings.simplefilter("error", getpass.GetPassWarning)
    password = getpass.getpass("Android PKCS12: ").encode("ascii")
    require(re.fullmatch(rb"[!-~]{20,128}", password))
    return password


def restore_check(root, expected):
    private(root, True)
    private(root / "pin.sha256")
    require(re.fullmatch(r"[a-f0-9]{64}", expected))
    require((root / "pin.sha256").read_bytes() == (expected + "\n").encode())
    require(certificate(root / "update.p12", prompt()) == expected)


def check_report(report, pin):
    require(re.fullmatch(r"[a-f0-9]{64}", pin))
    require(re.findall(r"^Signer #\d+ certificate SHA-256 digest: (.*)$", report, re.M) == [pin])
    require(re.search(r"^Verified using v2 scheme .*: true$", report, re.M))
    require("Android Debug" not in report)


def verify(apk, pin, tools):
    report = tool([tools / "apksigner", "verify", "--verbose", "--print-certs", apk]).decode()
    check_report(report, pin)


def sign(source, result, store, password, pin, tools):
    require(certificate(store, password) == pin)
    tool([tools / "apksigner", "sign", "--ks", store, "--ks-type", "PKCS12",
          "--ks-key-alias", ALIAS, "--ks-pass", "stdin", "--key-pass", "stdin",
          "--v2-signing-enabled", "true", "--v4-signing-enabled", "false",
          "--out", result, source], (password + b"\n") * 2)
    verify(result, pin, tools)


def sync_dir(root):
    fd = os.open(root, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def publish(root, signed, code):
    # Consume the number durably BEFORE exposing the APK. Crashes can leave gaps.
    outbox = root / "outbox"
    private(outbox, True)
    target = outbox / f"EatLand-{code}.apk"
    require(not os.path.lexists(target) and policy(root)[1] == code)
    with tempfile.NamedTemporaryFile(dir=root, delete=False) as counter:
        counter.write(f"{code}\n".encode())
        counter.flush()
        os.fsync(counter.fileno())
    os.replace(counter.name, root / "last-code")
    sync_dir(root)
    with signed.open("rb") as stream:
        os.fsync(stream.fileno())
    os.link(signed, target)
    sync_dir(outbox)
    return target


def main():
    guard(os.environ)
    require(sys.flags.isolated and os.getuid() != 0)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.umask(0o077)
    for path in (VAULT, Path(__file__).resolve().parent, Path.cwd()):
        require(not any((p / ".git").exists() for p in (path, *path.parents)))
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("next")
    check = commands.add_parser("check")
    check.add_argument("trusted_pin")
    seal = commands.add_parser("seal")
    seal.add_argument("unsigned", type=Path)
    seal.add_argument("approved_sha256")
    args = parser.parse_args()
    private(VAULT, True)
    fd = os.open(VAULT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action == "check":
            restore_check(VAULT, args.trusted_pin)
            print("PKCS12 verified", args.trusted_pin)
            return
        pin, code = policy(VAULT)
        if args.action == "next":
            print(code)
            return
        require(sys.stdin.isatty() and args.unsigned.is_file() and not args.unsigned.is_symlink())
        require(re.fullmatch(r"[a-f0-9]{64}", args.approved_sha256))
        with tempfile.TemporaryDirectory(dir=VAULT) as scratch:
            source, result = Path(scratch) / "in.apk", Path(scratch) / "out.apk"
            shutil.copyfile(args.unsigned, source)
            require(digest(source) == args.approved_sha256)
            inspect(source, code, TOOLS)
            password = prompt()
            sign(source, result, VAULT / "update.p12", password, pin, TOOLS)
            inspect(result, code, TOOLS, unsigned=False)
            require(policy(VAULT) == (pin, code))
            target = publish(VAULT, result, code)
            print(PACKAGE, code, pin, digest(target))
    finally:
        os.close(fd)


if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt):
        sys.exit("Android release refused. Check the trusted inputs and high-water mark.")
