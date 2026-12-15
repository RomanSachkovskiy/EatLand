#!/usr/bin/env python3
"""Check resolved client dependency output for server-only components."""

import argparse
from pathlib import Path
import re
import sys

DENIED = re.compile(
    r"org[.]postgresql|org[.]flywaydb|org[.]springframework(?:[.]boot)?"
    r"|(?<![\w.-])(?:postgres|postgresql|flyway|jdbc|spring_boot)(?![\w.-])",
    re.IGNORECASE,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("graphs", type=Path, nargs="+")
    args = parser.parse_args()
    for graph in args.graphs:
        text = graph.read_text()
        if not text.strip() or DENIED.search(text):
            print(f"Empty or prohibited dependency graph: {graph.name}", file=sys.stderr)
            return 1
        print(f"Client boundary passed: {graph.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
