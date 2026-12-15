#!/usr/bin/env python3
"""Build a Dart API template for the verified EatLand OpenAPI 1.0.0 surface."""

from pathlib import Path
import sys
import zipfile


def main():
    jar_path, target_path = map(Path, sys.argv[1:])
    with zipfile.ZipFile(jar_path) as jar:
        template = jar.read("dart/libraries/dio/api.mustache").decode("utf-8")
    # These three read-only success types are the only models used by DefaultApi.
    # Problem remains generated and exported for callers to decode error bodies.
    # The UUID path parameter also uses the generated API encoding helper.
    for original, replacement in (
        ("{{#includeLibraryTemplate}}api/imports{{/includeLibraryTemplate}}",
         "import 'package:built_value/serializer.dart';"),
        ("{{#imports}}import '{{.}}';\n{{/imports}}",
         "import 'package:eatland_sdk/src/api_util.dart';\n"
         "import 'package:eatland_sdk/src/model/auth_providers.dart';\n"
         "import 'package:eatland_sdk/src/model/current_account.dart';\n"
         "import 'package:eatland_sdk/src/model/planning_job_status.dart';"),
    ):
        if template.count(original) != 1:
            sys.exit("Dart API template changed; review imports against the pinned contract")
        template = template.replace(original, replacement)
    target_path.mkdir()
    (target_path / "api.mustache").write_text(template, encoding="utf-8")


if __name__ == "__main__":
    main()
