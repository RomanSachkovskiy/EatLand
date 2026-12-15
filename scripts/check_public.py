#!/usr/bin/env python3
"""Check paths and bytes that would actually be published."""

import base64
import hashlib
from pathlib import PurePosixPath
import re
import subprocess
import sys

ROOT_FILES = {"AGENTS.md", "README.md", ".gitignore", ".gitattributes"}
ROOT_DIRS = {".github", "apps", "contracts", "docs", "scripts"}
BLOCKED_PARTS = {".env", "build", ".dart_tool", ".gradle", ".toolchains", "node_modules",
                 "server", "flyway", "postgresql", "sdk-dart", "sdk-kotlin"}
BLOCKED_EXTENSIONS = {".pem", ".key", ".jks", ".keystore", ".p12", ".dump", ".sql",
                      ".apk", ".aab", ".zip", ".log", ".class", ".wasm"}
PATTERNS = (
    rb"-----BEGIN (?:OPENSSH |RSA |EC |DSA |ENCRYPTED )?PRIVATE KEY-----",
    rb"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b",
    rb"\b[0-9]{6,12}:[A-Za-z0-9_-]{30,}\b",
    rb"(?:postgres(?:ql)?|mysql)://[^\s/@:]+:[^\s/@]+@",
    rb"https?://(?:[^/\s]*\.(?:internal|lan|corp)\b|(?:10|127)\.\d+\.\d+\.\d+)",
    rb"(?i)\b(?:bot_token|database_password|EATLAND_SIGNING_BUNDLE_V1)\s*[:=]\s*['\"]?[A-Za-z0-9+/_.-]{24,}",
)
ENCODED_KEY = re.compile(rb"[A-Za-z0-9+/=]{70,}\.[A-Za-z0-9+/=]{4,}")


def inspect(path, data, mode="100644"):
    parts = PurePosixPath(path).parts
    if not parts or (path not in ROOT_FILES and parts[0] not in ROOT_DIRS):
        return "unexpected public path"
    if parts[0] == "apps" and (len(parts) < 3 or parts[1] not in {"eatland", "telegram"}):
        return "unexpected application"
    if any(part in BLOCKED_PARTS or part.startswith(".env.") for part in parts):
        return "prohibited path"
    if re.search(r"private[-_]openapi|audit[-_]report|server[-_]algorithm", path, re.I):
        return "closed material path"
    if mode not in {"100644", "100755"} or PurePosixPath(path).suffix.lower() in BLOCKED_EXTENSIONS:
        return "prohibited file type"
    wrapper_digests = {
        "apps/telegram/gradle/wrapper/gradle-wrapper.jar":
            "7d3a4ac4de1c32b59bc6a4eb8ecb8e612ccd0cf1ae1e99f66902da64df296172",
        "apps/eatland/android/gradle/wrapper/gradle-wrapper.jar":
            "b3a875ddc1f044746e1b1a55f645584505f4a10438c1afea9f15e92a7c42ec13",
    }
    if path in wrapper_digests:
        digest = hashlib.sha256(data).hexdigest()
        return None if digest == wrapper_digests[path] else "unapproved Gradle Wrapper JAR"
    if len(data) > 8 * 1024 * 1024 or b"\0" in data:
        return "oversized or unreviewed binary file"
    for pattern in PATTERNS:
        if re.search(pattern, data):
            return "sensitive content pattern"
    for token in ENCODED_KEY.findall(data):
        try:
            if b"OPENSSH PRIVATE KEY" in base64.b64decode(token.split(b".")[0], validate=True):
                return "encoded signing bundle"
        except ValueError:
            continue
    if path.endswith((".kts", ".yaml", ".lock", ".xml")) and re.search(
            rb"org\.postgresql|org\.flywaydb|org\.springframework\.boot", data):
        return "server-only dependency"
    return None


def git(*args):
    return subprocess.check_output(["git", *args])


def main():
    records = git("ls-files", "--stage", "-z").split(b"\0")
    count = 0
    failed = False
    for record in filter(None, records):
        metadata, raw_path = record.split(b"\t", 1)
        mode, oid, stage = metadata.decode().split()
        path = raw_path.decode("utf-8", errors="backslashreplace")
        if stage != "0" or mode not in {"100644", "100755"}:
            failure = "unmerged index entry or prohibited Git mode"
        else:
            failure = inspect(path, git("cat-file", "blob", oid), mode)
        if failure:
            print(f"{path!r}: {failure}", file=sys.stderr)
            failed = True
        count += 1
    if not count:
        print("No files in the Git index", file=sys.stderr)
        return 1
    if not failed:
        print(f"Public index check passed for {count} paths")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
