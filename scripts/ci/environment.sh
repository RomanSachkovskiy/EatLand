#!/bin/sh
set -eu
[ "${GITHUB_ACTIONS:-}" = true ] || { echo 'Run tool installation in GitHub Actions.' >&2; exit 1; }
[ "${EATLAND_SIGNING_BUNDLE_V1+x}${MOON_SIGNING_BUNDLE_V1+x}" = '' ] ||
  { echo 'Signing bundle bindings are prohibited in CI.' >&2; exit 1; }
if [ "${EATLAND_JAVA_ONLY:-}" != true ]; then
  python3 scripts/ci/flutter-release.py --expect "$EATLAND_FLUTTER_ARCHIVE_SHA256"
fi
python3 scripts/ci/parallel.py
printf '%s\n' "$PWD/.toolchains/flutter/bin" "$PWD/.toolchains/java/bin" >> "$GITHUB_PATH"
printf '%s\n' \
  "JAVA_HOME=$PWD/.toolchains/java" \
  "EATLAND_GENERATOR_JAR=$PWD/.toolchains/openapi-generator.jar" >> "$GITHUB_ENV"
