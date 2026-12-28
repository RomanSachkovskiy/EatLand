import os
import platform
import re
import shutil
import subprocess
from pathlib import Path
from xml.etree import ElementTree

from tools import CACHE, SDK, pins, ready, digest


def probe(*cmd, expect=".", timeout=30):
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout, text=True)
        data = (p.stdout + p.stderr).strip()
        match = re.search(expect, data)
        return ("PASS" if not p.returncode and match else "FAIL", data.splitlines()[0][:130] if data else str(p.returncode))
    except (OSError, subprocess.TimeoutExpired) as e:
        return "BLOCKED", type(e).__name__


def doctor(network=True, run_tools=True):
    result = {}

    def record(key, status, value):
        result[key] = dict(status=status, detail=value)

    def check(key, ok, value):
        record(key, "PASS" if ok else "BLOCKED", value)

    check("unsigned", os.environ["EATLAND_BOUND"] == "no", "binding=" + os.environ["EATLAND_BOUND"])
    check("host", platform.machine() == "x86_64", platform.platform() + " " + platform.freedesktop_os_release()["PRETTY_NAME"])
    memory = Path("/sys/fs/cgroup/memory.max")
    ram = memory.read_text().strip() if memory.exists() else "max"
    ram = int(ram) if ram.isdigit() else os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    check("RAM bytes", ram >= 8 * 2**30, ram)
    free = shutil.disk_usage(CACHE).free
    check("disk bytes", free >= 4 * 2**30, free)
    for cmd in ["python3", "git", "node", "npm", os.environ["EATLAND_CHROMIUM"], "zip", "unzip", "readelf", "sha256sum", "xz", "curl"]:
        record(cmd, *probe(cmd, "-v" if cmd in ("zip", "unzip") else "--version"))
    record("WebSocket", *probe("node", "-p", "typeof WebSocket", expect="function"))
    record("system Java", *probe("/usr/bin/java", "-version"))
    for name in ("gradle", "pub", "npm", "archives"):
        path = CACHE / name
        record("cache/" + name, "PASS" if path.is_dir() and any(path.iterdir()) else "NOT_TESTED", "populated directory")
    for key, (url, sha, dest) in pins().items():
        archive = CACHE / "archives" / sha
        record("archive/" + key, ("PASS" if not archive.is_symlink() and digest(archive) == sha else "FAIL")
               if archive.is_file() else "NOT_TESTED", sha)
        check("installed/" + key, ready(key, sha, dest), str(dest.relative_to(CACHE)))
        if network:
            status, code = probe("curl", "-qsIL", "--proto", "=https", "--max-time", "8",
                                 "-o", "/dev/null", "-w", "%{http_code}", url, expect=r"^2\d\d")
            check("https/" + key, status == "PASS", code)
    if network:
        for host, path in [("pub.dev", "/api/packages/test"), ("api.osv.dev", "/v1/querybatch"),
                           ("services.gradle.org", "/distributions/gradle-9.3.1-bin.zip"),
                           ("plugins.gradle.org", "/m2/"), ("dl.google.com", "/dl/android/maven2/master-index.xml")]:
            status, code = probe("curl", "-qsIL", "--proto", "=https", "--max-time", "8",
                                 "-o", "/dev/null", "-w", "%{http_code}", "https://" + host + path,
                                 expect=r"^(2\d\d|405)")
            check("https/" + host, status == "PASS", code)
    for project, version in (("eatland/android", "9.3.1"), ("telegram", "8.14.4")):
        root = Path("apps") / project
        props = (root / "gradle/wrapper/gradle-wrapper.properties").read_text()
        xml = ElementTree.parse(root / "gradle/verification-metadata.xml")
        check(project + " strict inputs", "LockMode.STRICT" in (root / "build.gradle.kts").read_text()
              and bool(xml.findall(".//{*}sha256")) and "gradle-" + version + "-bin.zip" in props
              and re.search(r'distributionSha256Sum=[0-9a-f]{64}', props), version)
    check("Kotlin pin", 'version "2.4.21"' in Path("apps/telegram/build.gradle.kts").read_text(), "2.4.21")
    check("AGP pin", 'version "9.1.1"' in Path("apps/eatland/android/settings.gradle.kts").read_text(), "9.1.1")
    check("SQLCipher lock", "net.zetetic:sqlcipher-android:4.22.0=" in Path("apps/eatland/android/app/gradle.lockfile").read_text(), "4.22.0")
    check("KVM", Path("/dev/kvm").is_char_device() and os.access("/dev/kvm", os.R_OK | os.W_OK), "/dev/kvm rw")
    for key, cmd, pattern in [
        ("java", ["java", "-version"], r"Temurin-21\.0\.13\.1\+2"),
        ("flutter", ["flutter", "--version", "--machine"], r'3\.50\.3'),
        ("dart", ["dart", "--version"], r"3\.14\.3"),
        ("generator", ["java", "-jar", str(CACHE / "openapi-generator.jar"), "version"], "7.28.0"),
        ("platform-tools", ["adb", "version"], "37.0.3"),
        ("cmdline-tools", ["sdkmanager", "--version"], "19.0"),
        ("emulator", ["emulator", "-version"], "37.3.10"),
        ("acceleration", ["emulator", "-accel-check"], r"(?m)^0$")]:
        dep = {"dart": "flutter", "acceleration": "emulator"}.get(key, key)
        if run_tools and result["installed/" + dep]["status"] == "PASS" and os.environ["EATLAND_BOUND"] == "no" and result["installed/java"]["status"] == "PASS":
            record(key, *probe(*cmd, expect=pattern))
        else:
            record(key, "BLOCKED", "unsigned verified installation required")
    for folder, version in (("platforms/android-36", "2"), ("build-tools/36.0.0", "36.0.0"),
                            ("ndk/28.2.13676358", "28.2.13676358"), ("system-images/android-36/default/x86_64", "2")):
        props = SDK / folder / "source.properties"
        check(folder, props.is_file() and re.search(r"(?m)^Pkg.Revision\s*=\s*" + re.escape(version)
                                                   + r"(?:\.0){0,2}\s*$", props.read_text()), version)
    for project, version in (("eatland/android", "9.3.1"), ("telegram", "8.14.4")):
        if network and run_tools and result["java"]["status"] == "PASS":
            record(project + " wrapper", *probe("bash", "-c", 'cd "$1" && ./gradlew --no-daemon --version',
                                               "doctor", "apps/" + project, expect="Gradle " + re.escape(version), timeout=120))
        else:
            record(project + " wrapper", "NOT_TESTED", "requires unsigned doctor with Java")
    return result
