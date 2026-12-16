#!/usr/bin/env python3
"""Query OSV for the versions resolved by otherwise strict client builds."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import urllib.error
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


def verify_inventory(path, dependencies):
    inventory = set()
    for line in path.read_text().splitlines():
        if not line.startswith(("| Pub |", "| Maven |")):
            continue
        match = re.fullmatch(r"\| (Pub|Maven) \| `([^`]+)` \| `([^`]+)` \| .+ \| .+ \|", line)
        if not match or match.groups() in inventory:
            raise AuditInputError("Malformed or duplicate dependency inventory entry")
        inventory.add(match.groups())
    resolved = set(dependencies)
    if inventory != resolved:
        missing = sorted(resolved - inventory)
        extra = sorted(inventory - resolved)
        raise AuditInputError(f"Inventory differs from resolution, missing={missing}, extra={extra}")


def audit(dependencies, report):
    findings = 0
    for offset in range(0, len(dependencies), 100):
        batch = dependencies[offset:offset + 100]
        query = {"queries": [
            {"package": {"ecosystem": ecosystem, "name": name}, "version": version}
            for ecosystem, name, version in batch
        ]}
        request = urllib.request.Request(OSV_URL, json.dumps(query).encode(),
                                         headers={"Content-Type": "application/json"})
        report["batches_requested"] += 1
        with urllib.request.urlopen(request, timeout=30) as response:
            if response.url != OSV_URL:
                raise AuditInputError("Unexpected OSV API origin")
            results = json.load(response)["results"]
        if not isinstance(results, list) or len(results) != len(batch):
            raise AuditInputError("OSV batch result length mismatch")
        for (ecosystem, name, version), result in zip(batch, results):
            if (not isinstance(result, dict) or set(result) - {"vulns", "next_page_token"}
                    or result.get("next_page_token")):
                raise AuditInputError("Incomplete OSV response")
            vulnerabilities = result.get("vulns", [])
            if not isinstance(vulnerabilities, list):
                raise AuditInputError("Invalid OSV vulnerability result")
            advisories = []
            for finding in vulnerabilities:
                advisory = finding["id"]
                if not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", advisory):
                    raise AuditInputError("Invalid OSV advisory ID")
                advisories.append(advisory)
                print(f"{ecosystem} {name} {version}: {advisory}")
            report["responses"].append({
                "ecosystem": ecosystem, "name": name, "version": version,
                "advisories": sorted(set(advisories)),
            })
            findings += len(set(advisories))
            report["findings"] = findings
    print(f"OSV checked {len(dependencies)} resolved package versions, {findings} findings")
    return int(findings > 0)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pub", type=Path, action="append", required=True)
    parser.add_argument("--maven", type=Path, action="append", required=True)
    parser.add_argument("--inventory", type=Path)
    parser.add_argument("--evidence", type=Path)
    args = parser.parse_args()
    report = {
        "source": OSV_URL, "started_utc": datetime.now(timezone.utc).isoformat(),
        "status": "incomplete", "queries": [], "responses": [],
        "batches_requested": 0, "findings": 0, "error": None,
    }
    try:
        dependencies = read_graphs(args.pub, args.maven)
        report["queries"] = [
            {"ecosystem": ecosystem, "name": name, "version": version}
            for ecosystem, name, version in dependencies
        ]
        if args.inventory:
            verify_inventory(args.inventory, dependencies)
        code = audit(dependencies, report)
        report["status"] = "advisories" if code else "clear"
        return code
    except AuditInputError as error:
        report["error"] = str(error)
        print(f"Dependency audit incomplete: {error}", file=sys.stderr)
        return 2
    except urllib.error.URLError as error:
        status = error.code if isinstance(error, urllib.error.HTTPError) else None
        report["error"] = {"kind": "network", "http_status": status}
        print("Dependency audit incomplete: OSV network error", file=sys.stderr)
        return 2
    except (OSError, ValueError, TypeError, KeyError) as error:
        report["error"] = type(error).__name__
        print(f"Dependency audit incomplete: {type(error).__name__}", file=sys.stderr)
        return 2
    finally:
        if args.evidence:
            report["query_count"] = len(report["queries"])
            report["response_count"] = len(report["responses"])
            report["incomplete_count"] = report["query_count"] - report["response_count"]
            report["finished_utc"] = datetime.now(timezone.utc).isoformat()
            args.evidence.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    sys.exit(main())
