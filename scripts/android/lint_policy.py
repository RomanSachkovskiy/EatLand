"""Verify the closed Maven input set before extending a disposable copy."""
from functools import lru_cache
import hashlib
import http.client
import os
from pathlib import Path
import ssl
import sys
from xml.etree import ElementTree as ET

VERSION = "32.1.1"
METADATA = "apps/eatland/android/gradle/verification-metadata.xml"
ORIGINAL = "f1ee850c49f47d59fcc725c2fb7cb7f1e14e14d37df2066810758d0e39ad1c92"
# group, POM, JAR. The manifest-merger JAR is already pinned in ORIGINAL.
INPUTS = {
    "manifest-merger": ("com.android.tools.build",
        "c43719b0176ea47759df19e56ba0a820690001928697b2a2f9a36795446bba4c",
        "d47df6c863a89c5b33a1ca2227e2e68697dfa886937ef1494729762992cc4b0b"),
    "intellij-core": ("com.android.tools.external.com-intellij",
        "540446e443f5223dddfa1ddf5a2289444e3c4c269a9e59202edc40c8f35c4580",
        "975b9eeca60ff222f2f38524d05f02da3b8ccfd1a7449fa211d6e88423888cb6"),
    "kotlin-compiler": ("com.android.tools.external.com-intellij",
        "e4aa1d5526a2ef5b252e5ec7f9bdea487e668fc1d28a20669e4636fb6c1983a2",
        "9351e61defe2f25e632e2cbc34ee864a7b017d193c99cadf05650a061c843297"),
    "uast": ("com.android.tools.external.org-jetbrains",
        "1f18ccb2738396ca638fec06ebc85d9a38f8431dc6256a08a7b72a43dd1eff7d",
        "b75a953d4dc82baaec5d79b84b5910fd10c58c0bf0ef664e66441356ff15bf4d"),
    "lint-api": ("com.android.tools.lint",
        "030edd505392542ec0dc6bfa506244af7408bc58e363f165a5f038d339c41bca",
        "e5fadcb6d525fc9fcdcb86abe89a5865d36f79070e18ca2d50dc8bcf83bda4b0"),
    "lint-checks": ("com.android.tools.lint",
        "f772a85492f1f814568aedb189f49437a6bf0b28fc4294dc36a89482abaeb245",
        "4bf382af26feffb5b06b4ed7506ab296bd8b6aa392634fcac129073d6ec0f0c4"),
    "lint-gradle": ("com.android.tools.lint",
        "c0c986d73bb576db9dbd35fcc8ec4d0f7b994cf1bbfa4c3a08cb9fd7d5d56fe3",
        "0abdb1b1cd9a0bb7b9488500646a016f2c053bb31ba427645d6bf563feb93821"),
    "lint": ("com.android.tools.lint",
        "5f06416e5754fd2cdb7fbd0c55038e0045e31955f69d8b296298881ad3136d2f",
        "1299a6551416dc953ef88000c5bf4f7db504162b3e65ce9d63f9c9048b5e2f8a"),
    "play-sdk-proto": ("com.android.tools",
        "2c3d001f09cc6852dafb76997f5d50313e378befb78482ebe007699a813e1a52",
        "c6fc15a5c203064cfd2c8a176fdeac72ae0a2d743ec47a2e66a0238d8d870b6b"),
    "groovy": ("org.codehaus.groovy",
        "51b731e5cff121efd6d320f4a801cd616869c5bed4e9c0e353b29060b1d2355f",
        "c92c92c4b9b183f9981ba7399f36592e5e3ad6f4cdac7101b5a22cc17998d13f"),
}

# Exact boundary of the ten POMs. No dependency may supply a download URL.
GAV = {name: (entry[0], name, "3.0.22" if name == "groovy" else VERSION)
       for name, entry in INPUTS.items()}
for group, version, modules in (
    ("com.android.tools", VERSION, "common sdklib sdk-common"),
    ("com.android.tools.lint", VERSION, "lint-model lint-typedef-remover"),
    ("com.android.tools.layoutlib", VERSION, "layoutlib-api"),
    ("com.android.tools.analytics-library", VERSION, "protos shared tracker"),
    ("com.android.tools.build", "9.1.1", "builder-model"),
    ("com.google.code.gson", "2.11.0", "gson"),
    ("com.google.guava", "33.3.1-jre", "guava"),
    ("com.google.protobuf", "3.25.5", "protobuf-java"),
    ("org.jetbrains.kotlin", "2.2.10", "kotlin-stdlib kotlin-reflect kotlin-stdlib-jdk8"),
    ("org.ow2.asm", "9.9", "asm asm-analysis asm-commons asm-tree"),
    ("commons-io", "2.16.1", "commons-io"),
    ("net.sf.kxml", "2.3.0", "kxml2"),
):
    GAV.update({name: (group, name, version) for name in modules.split()})

# These optional edges are checked, never fetched or pinned.
OPTIONAL = [
    ("com.thoughtworks.xstream", "xstream", "1.4.20"),
    ("org.fusesource.jansi", "jansi", "2.4.1"),
    ("org.apache.ivy", "ivy", "2.5.2"),
    ("org.codehaus.gpars", "gpars", "1.2.1"),
    ("com.tunnelvisionlabs", "antlr4-runtime", "4.9.0"),
]

# Compile then runtime, in published order.
EDGES = {
    "lint-gradle": ("", "intellij-core kotlin-compiler uast common lint lint-typedef-remover groovy"),
    "lint": ("lint-api lint-checks", "intellij-core kotlin-compiler uast protos shared tracker "
             "manifest-merger common layoutlib-api sdk-common sdklib guava kotlin-reflect kotlin-stdlib-jdk8"),
    "lint-api": ("lint-model intellij-core kotlin-compiler uast manifest-merger common layoutlib-api "
                 "sdk-common sdklib commons-io kxml2 kotlin-reflect kotlin-stdlib-jdk8 asm asm-commons asm-tree",
                 "builder-model guava"),
    "lint-checks": ("lint-api kotlin-stdlib-jdk8", "intellij-core kotlin-compiler uast common layoutlib-api "
                    "play-sdk-proto sdk-common sdklib gson guava protobuf-java kxml2 asm-analysis"),
    "manifest-merger": ("", "common sdklib sdk-common gson kotlin-stdlib"),
    "play-sdk-proto": ("", "protobuf-java"),
    "intellij-core": ("", ""), "kotlin-compiler": ("", ""), "uast": ("", ""),
}


def require(ok):
    if not ok:
        raise ValueError("Lint policy rejected")


def check_pom(name, raw):
    require(b"<!DOCTYPE" not in raw and b"<!ENTITY" not in raw)
    project = ET.fromstring(raw)
    ns = "{http://maven.apache.org/POM/4.0.0}"

    def coordinate(node):
        return tuple(node.findtext(ns + key) for key in ("groupId", "artifactId", "version"))

    require(project.tag == ns + "project" and coordinate(project) == GAV[name])
    if name == "groovy":
        require(project.findtext(ns + "packaging") == "jar")
        for tag in ("parent", "dependencyManagement", "profiles", "repositories"):
            require(project.find(ns + tag) is None)
        direct = project.findall(ns + "dependencies/" + ns + "dependency")
        require(direct == list(project.iter(ns + "dependency")))
        require([coordinate(dep) for dep in direct] == OPTIONAL)
        require(all(dep.findtext(ns + "scope") == "runtime" and dep.findtext(ns + "optional") == "true"
                    for dep in direct))
        return
    actual = [(coordinate(dep), dep.findtext(ns + "scope")) for dep in project.iter(ns + "dependency")]
    expected = [(GAV[item], scope) for scope, names in zip(("compile", "runtime"), EDGES[name])
                for item in names.split()]
    require(actual == expected)


def fetch(name, ext, suffix, consume):
    require(name in INPUTS and ext in ("pom", "jar") and suffix in ("", ".sha256", ".sha512", ".sha1", ".md5"))
    group, _, version = GAV[name]
    if name == "groovy":
        require(GAV[name] == ("org.codehaus.groovy", "groovy", "3.0.22"))
        host, prefix = "repo.maven.apache.org", "/maven2"
    else:
        host, prefix = "dl.google.com", "/dl/android/maven2"
    path = f"{prefix}/{group.replace('.', '/')}/{name}/{version}/{name}-{version}.{ext}{suffix}"
    # No redirect handler, environment proxy, credentials, or cache.
    connection = http.client.HTTPSConnection(host, timeout=30, context=ssl.create_default_context())
    try:
        connection.request("GET", path, headers={"Accept-Encoding": "identity"})
        with connection.getresponse() as response:
            if name != "groovy" and response.status == 404 and suffix in (".sha512", ".sha1", ".md5"):
                return False
            require(response.status == 200 and response.getheader("Content-Encoding", "identity") == "identity")
            limit = 256 if suffix else (256 * 1024 if ext == "pom" else 160 * 1024 * 1024)
            count = 0
            while block := response.read(256 * 1024):
                count += len(block)
                require(count <= limit)
                consume(block)
            require(count and int(response.getheader("Content-Length", str(count))) == count)
            return True
    finally:
        connection.close()


def verify_file(name, ext):
    expected = INPUTS[name][1 if ext == "pom" else 2]
    sums = {alg: hashlib.new(alg, usedforsecurity=alg in ("sha256", "sha512"))
            for alg in ("sha256", "sha512", "sha1", "md5")}
    pom = bytearray()

    def update(block):
        for digest in sums.values():
            digest.update(block)
        if ext == "pom":
            pom.extend(block)

    require(fetch(name, ext, "", update) and sums["sha256"].hexdigest() == expected)
    for alg, digest in sums.items():
        sidecar = bytearray()
        if fetch(name, ext, "." + alg, sidecar.extend):
            require(sidecar.strip().lower() == digest.hexdigest().encode())
        else:
            require(name != "groovy" and alg != "sha256")
    if ext == "pom":
        check_pom(name, bytes(pom))
    print("Maven verified", ":".join(GAV[name]), ext, expected, flush=True)


@lru_cache(maxsize=1)
def preflight():
    require(not any(k in os.environ for k in ("EATLAND_SIGNING_BUNDLE_V1", "MOON_SIGNING_BUNDLE_V1",
                                             "EATLAND_DEBUG_KEYSTORE")))
    require(os.getenv("GITHUB_EVENT_NAME") not in ("pull_request", "pull_request_target"))
    require(not (Path.home() / ".eatland-android").is_symlink() and not (Path.home() / ".eatland-android").exists())
    for ext in ("pom", "jar"):
        for name in INPUTS:
            print("Maven checking", name, ext, flush=True)
            verify_file(name, ext)
    return True


EFFECTIVE = "280a4537c925f66ee49bab2eab47bd9f6affc88a01916cb5634f1ee4638646ce"


def extended(original):
    """Pure byte splice for auditing. Only install() may write it into a build."""
    require(hashlib.sha256(original).hexdigest() == ORIGINAL)
    text = original.decode()
    for name, (group, pom, jar) in INPUTS.items():
        version = GAV[name][2]
        opening = f'      <component group="{group}" name="{name}" version="{version}">\n'
        artifacts = ""
        for ext, digest in (("pom", pom), ("jar", jar)):
            if name == "manifest-merger" and ext == "jar":
                continue
            artifacts += (f'         <artifact name="{name}-{version}.{ext}">'
                          f'<sha256 value="{digest}"/></artifact>\n')
        if name == "manifest-merger":
            require(text.count(opening) == 1)
            text = text.replace(opening, opening + artifacts)
        else:
            require(opening not in text)
            closing = "   </components>"
            text = text.replace(closing, opening + artifacts + "      </component>\n" + closing)
    result = text.encode()
    require(hashlib.sha256(result).hexdigest() == EFFECTIVE)
    components = {tuple(c.attrib[key] for key in ("group", "name", "version"))
                  for c in ET.fromstring(result).findall(".//{*}component")}
    require(set(GAV.values()) <= components)
    return result


def install(root):
    path = root / METADATA
    require(root.is_absolute() and path.resolve(strict=True) == path and path.stat().st_nlink == 1)
    require(not (root / ".git").exists() and root != Path(__file__).resolve().parents[2])
    original = path.read_bytes()
    require(hashlib.sha256(original).hexdigest() == ORIGINAL)
    require(preflight())
    result = extended(original)
    require(path.read_bytes() == original)
    path.write_bytes(result)
    require(path.read_bytes() == result)
    print("Lint policy", ORIGINAL, "->", EFFECTIVE, flush=True)


if __name__ == "__main__":
    try:
        require(preflight())
        extended(Path(METADATA).read_bytes())
        print("Verified POM graph and policy", ORIGINAL, EFFECTIVE)
    except Exception:
        sys.exit("Maven Lint preflight failed")
