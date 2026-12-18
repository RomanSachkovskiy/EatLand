#!/bin/bash
set -euo pipefail
[[ $GITHUB_ACTIONS == true && $WORKERS =~ ^[24]$ ]]
export GRADLE_OPTS="-Dorg.gradle.workers.max=$WORKERS"
ci="$GITHUB_WORKSPACE/scripts/ci"
build() {
  time flutter build apk --debug --no-pub --dart-define=EATLAND_API_ORIGIN= "$@"
}
if [[ $PROBE == true ]]; then
  mkdir -p "$HOME/.gradle/init.d"
  cp "$ci/profile.init.gradle" "$HOME/.gradle/init.d/eatland.gradle"
  trap 'rm -f "$HOME/.gradle/init.d/eatland.gradle"' EXIT
  build --verbose > "$RUNNER_TEMP/compile.txt" 2>&1 || {
    tail -100 "$RUNNER_TEMP/compile.txt"
    exit 1
  }
  grep 'EATLAND_TIME' "$RUNNER_TEMP/compile.txt"
  grep -Ec 'Downloading |Resource missing|Cached resource' "$RUNNER_TEMP/compile.txt" || true
else
  build
fi
