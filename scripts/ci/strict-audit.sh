#!/bin/sh
set -eu
[ "${GITHUB_ACTIONS:-}" = true ] || { echo 'Run dependency auditing in GitHub Actions.' >&2; exit 1; }
root=$PWD
(
  cd packages/sdk-dart
  dart pub deps --json > "$RUNNER_TEMP/dart-sdk-dependencies.json"
)
(
  cd apps/eatland/android
  EATLAND_GRAPH_OUTPUT="$RUNNER_TEMP/android-dependencies.json" \
    ./gradlew --no-daemon --dependency-verification strict -I "$root/scripts/ci/dependencies.init.gradle" eatlandResolvedDependencies
)
(
  cd apps/telegram
  EATLAND_GRAPH_OUTPUT="$RUNNER_TEMP/telegram-dependencies.json" \
    ./gradlew --no-daemon --dependency-verification strict -I "$root/scripts/ci/dependencies.init.gradle" eatlandResolvedDependencies
)
python3 scripts/check_dependency_graph.py "$RUNNER_TEMP/android-dependencies.json" "$RUNNER_TEMP/telegram-dependencies.json"
python3 scripts/ci/audit-dependencies.py \
  --pub "$RUNNER_TEMP/flutter-dependencies.json" --pub "$RUNNER_TEMP/dart-sdk-dependencies.json" \
  --maven "$RUNNER_TEMP/android-dependencies.json" --maven "$RUNNER_TEMP/telegram-dependencies.json"
