#!/bin/sh
# Run only from the verified owner main bootstrap workflow.
set -eu
[ "${GITHUB_ACTIONS:-}" = true ] || { echo 'Run lock bootstrap in GitHub Actions.' >&2; exit 1; }
root=$PWD
output=${1:?Artifact output directory required}
case "$output" in "$RUNNER_TEMP"/eatland-bootstrap-*) ;; *) exit 2 ;; esac
scripts/generate-sdks
(
  cd packages/sdk-dart
  dart pub get
  dart run build_runner build
)
(
  cd apps/eatland
  flutter pub get
  flutter build apk --debug --config-only
  cd android
  EATLAND_GRAPH_OUTPUT="$RUNNER_TEMP/android-bootstrap-graph.json" \
    ./gradlew --no-daemon --write-locks --write-verification-metadata sha256 \
      -I "$root/scripts/ci/dependencies.init.gradle" \
      -Ptarget-platform=android-arm,android-arm64,android-x64 \
      -Ptarget=lib/main.dart :app:assembleDebug eatlandResolvedDependencies
)
(
  cd apps/telegram
  EATLAND_GRAPH_OUTPUT="$RUNNER_TEMP/telegram-bootstrap-graph.json" \
    ./gradlew --no-daemon --write-locks --write-verification-metadata sha256 \
      -I "$root/scripts/ci/dependencies.init.gradle" build :sdk:build eatlandResolvedDependencies
)
mkdir -m 700 -- "$output"
for file in \
  apps/eatland/pubspec.lock \
  apps/eatland/android/app/gradle.lockfile \
  apps/eatland/android/gradle/verification-metadata.xml \
  apps/telegram/gradle.lockfile \
  apps/telegram/sdk/gradle.lockfile \
  apps/telegram/gradle/verification-metadata.xml; do
  [ -s "$file" ] && [ ! -L "$file" ]
  install -D -m 644 -- "$file" "$output/$file"
done
test -s packages/sdk-dart/pubspec.lock
install -D -m 644 packages/sdk-dart/pubspec.lock "$output/scripts/locks/sdk-dart.pubspec.lock"
{
  printf 'kind=dependency-bootstrap\ncommit=%s\nrun=%s\nattempt=%s\n' \
    "$GITHUB_SHA" "$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT"
  printf 'flutter_archive_sha256=%s\n' "$EATLAND_FLUTTER_ARCHIVE_SHA256"
  cat "$RUNNER_TEMP/eatland-android-sha256.txt"
  flutter --version --machine
  dart --version 2>&1
  java -version 2>&1
} > "$output/BOOTSTRAP.txt"
(
  cd "$output"
  find apps scripts -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > SHA256SUMS
)
[ "$(git -C "$root" rev-parse HEAD)" = "$GITHUB_SHA" ]
