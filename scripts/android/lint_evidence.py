"""Read-only evidence for a failed strict Lint resolution on the disposable runner."""
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
from xml.etree import ElementTree

METADATA = "apps/eatland/android/gradle/verification-metadata.xml"
# AGP 9.1.1 tool family only. No path, URL or label supplied by the failing build.
MODULES = {
    "com.android.tools.lint": ("lint-gradle", "lint", "lint-api", "lint-checks",
                               "lint-model", "lint-typedef-remover", "lint-cli", "lint-reporter"),
    "com.android.tools.external.com-intellij": ("intellij-core", "kotlin-compiler"),
    "com.android.tools.external.org-jetbrains": ("uast",),
    "com.android.tools": ("common", "sdk-common", "sdklib", "annotations", "repository"),
    "com.android.tools.build": ("manifest-merger",),
    "com.android.tools.layoutlib": ("layoutlib-api",),
}
VERSION = "32.1.1"


def observations(home, xml, extra=()):
    pins = {}
    for component in ElementTree.fromstring(xml).findall(".//{*}component"):
        gav = tuple(component.attrib[k] for k in ("group", "name", "version"))
        for artifact in component.findall("{*}artifact"):
            pins[gav, artifact.attrib["name"]] = {
                item.attrib["value"] for item in artifact.findall("{*}sha256")
            }

    cache = home / "caches/modules-2/files-2.1"
    budget = 512 * 1024 * 1024
    allowed = {(group, name, VERSION) for group, modules in MODULES.items() for name in modules}
    allowed.add(("org.codehaus.groovy", "groovy-bom", "3.0.22"))
    for gav in sorted(allowed.union(extra)):
        group, module, version = gav
        directory = cache.joinpath(*gav)
        if directory.resolve() != directory or not directory.is_dir():
            continue
        for index, slot in enumerate(directory.iterdir()):
            if index >= 12:
                raise ValueError
            if not re.fullmatch("[0-9a-f]{1,40}", slot.name) or slot.is_symlink() or not slot.is_dir():
                continue
            for ext in ("pom", "module", "jar"):
                name = f"{module}-{version}.{ext}"
                path = slot / name
                try:
                    info = path.lstat()
                except FileNotFoundError:
                    continue
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    continue
                budget -= info.st_size
                if not 0 < info.st_size <= 160 * 1024 * 1024 or budget < 0:
                    raise ValueError
                # SHA-1 is only the Gradle cache address, never a trust decision.
                fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                with os.fdopen(fd, "rb") as stream:
                    if os.fstat(fd) != info:
                        raise ValueError
                    address, content = hashlib.sha1(), hashlib.sha256()
                    remaining = info.st_size
                    while remaining:
                        block = stream.read(min(remaining, 1024 * 1024))
                        if not block:
                            raise ValueError
                        address.update(block)
                        content.update(block)
                        remaining -= len(block)
                    if stream.read(1) or address.hexdigest().lstrip("0") != slot.name.lstrip("0"):
                        raise ValueError
                    digest = content.hexdigest()
                expected = pins.get((gav, name), set())
                if digest not in expected:
                    yield ("CONFLICT" if expected else "UNPINNED", ":".join(gav), name, digest)


def report(tree):
    home = Path(os.environ["RUNNER_TEMP"]) / "upgrade-gradle"
    if (not re.fullmatch("[0-9a-f]{40}", tree) or not home.is_absolute()
            or str(home) != os.environ["GRADLE_USER_HOME"] or home.resolve() != home):
        raise ValueError
    xml = subprocess.check_output(["git", "--no-replace-objects", "cat-file", "blob",
                                   tree + ":" + METADATA], stderr=subprocess.DEVNULL, timeout=10)
    from lint_policy import GAV, OPTIONAL, extended
    xml = extended(xml)
    rows = sorted(set(observations(home, xml, (*GAV.values(), *OPTIONAL))))
    print("Lint cache observations only; no trust granted. Metadata SHA256", hashlib.sha256(xml).hexdigest())
    for row in rows[:64]:
        print("LINT_REVIEW", *row)
    print("Lint evidence limited" if len(rows) > 64 else "Lint observations", len(rows), flush=True)
