#!/usr/bin/env python3
"""Query OSV for the versions resolved by otherwise strict client builds."""

import argparse
import json
from pathlib import Path
import re
import sys
import urllib.request

OSV_URL = "https://api.osv.dev/v1/querybatch"
MAVEN_NAME = re.compile(r"[A-Za-z0-9._-]+:[A-Za-z0-9._-]+")
VERSION = re.compile(r"[A-Za-z0-9._+-]+")
PUB_NAME = re.compile(r"[a-z_][a-z0-9_]*")


class AuditInputError(ValueError):
    """Diagnostic with a fixed message that can be printed in CI."""



def read_graphs(pub_graphs, maven_graphs):
    dependencies = set()
    for path in pub_graphs:
        packages = json.loads(path.read_text())["packages"]
        for package in packages:
            source = package["source"]
            name = package["name"]
            if source in {"root", "sdk"} or (source, name) == ("path", "eatland_sdk"):
                continue
            if source != "hosted" or not PUB_NAME.fullmatch(name):
                raise AuditInputError(f"{path.name}: unsupported Dart dependency source or package name")
            dependencies.add(("Pub", name, package["version"]))
    for path in maven_graphs:
        packages = json.loads(path.read_text())
        if not packages:
            raise AuditInputError(f"{path.name}: empty Maven graph")
        for package in packages:
            if package["ecosystem"] != "Maven" or not MAVEN_NAME.fullmatch(package["name"]):
                raise AuditInputError(f"{path.name}: unsupported Maven coordinate")
            dependencies.add(("Maven", package["name"], package["version"]))
    if not {item[0] for item in dependencies} == {"Maven", "Pub"}:
        raise AuditInputError("Both Maven and Pub dependency graphs are required")
    if any(not VERSION.fullmatch(version) for _, _, version in dependencies):
        raise AuditInputError("Invalid resolved version")
    return sorted(dependencies)


def audit(dependencies):
    findings = 0
    for offset in range(0, len(dependencies), 100):
        batch = dependencies[offset:offset + 100]
        query = {"queries": [
            {"package": {"ecosystem": ecosystem, "name": name}, "version": version}
            for ecosystem, name, version in batch
        ]}
        request = urllib.request.Request(OSV_URL, json.dumps(query).encode(),
                                         headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=30) as response:
            if response.url != OSV_URL:
                raise AuditInputError("Unexpected OSV API origin")
            results = json.load(response)["results"]
        if len(results) != len(batch):
            raise AuditInputError("OSV batch result length mismatch")
        for dependency, result in zip(batch, results):
            if result.get("next_page_token"):
                raise AuditInputError("Incomplete OSV response")
            for finding in result.get("vulns", []):
                advisory = finding["id"]
                if not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", advisory):
                    raise AuditInputError("Invalid OSV advisory ID")
                print(f"{' '.join(dependency)}: {advisory}")
                findings += 1
    print(f"OSV checked {len(dependencies)} resolved package versions, {findings} findings")
    return int(findings > 0)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pub", type=Path, action="append", required=True)
    parser.add_argument("--maven", type=Path, action="append", required=True)
    args = parser.parse_args()
    try:
        return audit(read_graphs(args.pub, args.maven))
    except AuditInputError as error:
        print(f"Dependency audit incomplete: {error}", file=sys.stderr)
        return 2
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"Dependency audit incomplete: {type(error).__name__}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
