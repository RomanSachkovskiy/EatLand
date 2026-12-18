#!/bin/sh
set -eu
[ "${GITHUB_ACTIONS:-}" = true ] || { echo 'Run dependency auditing in GitHub Actions.' >&2; exit 1; }
evidence="$RUNNER_TEMP/eatland-dependency-evidence"
mkdir -m 700 "$evidence"
printf 'sha=%s\ntree=%s\nrun=%s\nattempt=%s\nevent=%s\n' \
  "$GITHUB_SHA" "$(git rev-parse HEAD^{tree})" "$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT" \
  "$GITHUB_EVENT_NAME" > "$evidence/provenance.txt"
for kind in android telegram pub; do
  folder="$RUNNER_TEMP/graphs/$kind"
  case "$kind" in
    android) expected=$ANDROID_GRAPH ;;
    telegram) expected=$TELEGRAM_GRAPH ;;
    pub) expected=$PUB_GRAPH ;;
  esac
  python3 scripts/ci/transfer.py verify "$kind" "$folder" "$expected"
  cp "$folder/"*-dependencies.json "$RUNNER_TEMP/"
  cp "$folder/"*-dependencies.json "$evidence/"
  cp "$folder/manifest.json" "$evidence/$kind.json"
done
python3 scripts/check_dependency_graph.py "$RUNNER_TEMP/"*-dependencies.json
python3 scripts/ci/audit-dependencies.py \
  --pub "$RUNNER_TEMP/flutter-dependencies.json" --pub "$RUNNER_TEMP/dart-sdk-dependencies.json" \
  --maven "$RUNNER_TEMP/android-dependencies.json" --maven "$RUNNER_TEMP/telegram-dependencies.json" \
  --inventory docs/third-party/DEPENDENCIES.md --evidence "$evidence/osv.json"
