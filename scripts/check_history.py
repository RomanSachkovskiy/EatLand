#!/usr/bin/env python3
"""Verify author, committer, ancestry and SSH signatures on owner main."""

import argparse
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import os
from pathlib import Path
import sys
import tempfile

loader = SourceFileLoader("eatland_signing", str(Path(__file__).with_name("git-eatland")))
spec = spec_from_loader(loader.name, loader)
signing = module_from_spec(spec)
sys.modules[loader.name] = signing
loader.exec_module(signing)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--before", required=True)
    parser.add_argument("--after", required=True)
    args = parser.parse_args()
    trust = signing.Trust()
    os.environ["EATLAND_SIGNING_MODE"] = "cloud-personal"
    os.environ["EATLAND_SIGNING_FINGERPRINT"] = trust.fingerprint
    with tempfile.TemporaryDirectory() as tmp:
        _, _, allowed = signing.public_key(trust, Path(tmp))
        base = signing.ROOT if args.before == "0" * 40 else args.before
        signing.require(signing.OID.fullmatch(args.after), "invalid pushed TIP")
        signing.require(base == signing.ROOT or signing.OID.fullmatch(base), "invalid before ref")
        revision = args.after if base == signing.ROOT else f"{base}..{args.after}"
        tips = signing.output(signing.git("rev-list", "--reverse", revision)).splitlines()
        signing.require(tips and tips[-1] == args.after, "empty or unexpected push range")
        for tip in tips:
            tree = signing.output(signing.git("rev-parse", f"{tip}^{{tree}}"))
            title = signing.output(signing.git("show", "-s", "--format=%s", tip))
            signing.verify(trust, allowed, base, tree, tip, title)
            base = tip
    print(f"Verified {len(tips)} owner commit(s)")


if __name__ == "__main__":
    try:
        main()
    except signing.Rejected as exc:
        sys.exit(f"Owner history verification failed: {exc}")
