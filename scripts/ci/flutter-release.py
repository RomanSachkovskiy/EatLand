#!/usr/bin/env python3
"""Read the official Flutter release record for the pinned Linux archive."""

import argparse
import json
import re
import sys
import urllib.request

BASE = "https://storage.googleapis.com/flutter_infra_release/releases"
ARCHIVE = "stable/linux/flutter_linux_3.50.3-stable.tar.xz"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--expect")
    args = parser.parse_args()
    with urllib.request.urlopen(f"{BASE}/releases_linux.json", timeout=30) as source:
        if source.url != f"{BASE}/releases_linux.json":
            sys.exit("Unexpected Flutter metadata origin")
        metadata = json.load(source)
    if metadata.get("base_url") != BASE:
        sys.exit("Unexpected Flutter archive origin")
    releases = [entry for entry in metadata["releases"] if entry["archive"] == ARCHIVE]
    if len(releases) != 1:
        sys.exit("Expected one pinned Linux Flutter release")
    release = releases[0]
    digest = release.get("sha256", "")
    if (release.get("version"), release.get("channel"), release.get("dart_sdk_version")) != (
        "3.50.3", "stable", "3.14.3",
    ) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        sys.exit("Unexpected Flutter release metadata")
    if args.expect is not None and digest != args.expect:
        sys.exit("Official Flutter digest differs from the reviewed digest")
    print(json.dumps({key: release[key] for key in
                      ("archive", "version", "channel", "dart_sdk_version", "sha256", "hash")},
                     sort_keys=True))


if __name__ == "__main__":
    main()
