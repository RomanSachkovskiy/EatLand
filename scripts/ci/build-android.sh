#!/bin/bash
set -euo pipefail
[[ $GITHUB_ACTIONS == true && $WORKERS =~ ^[24]$ ]]
export GRADLE_OPTS="-Dorg.gradle.workers.max=$WORKERS"
ci="$GITHUB_WORKSPACE/scripts/ci"
wrapper="$PWD/android/gradlew"
original="$wrapper.eatland-original"
log=$(mktemp "$RUNNER_TEMP/gradle-build.XXXXXXXX")
profile="$HOME/.gradle/init.d/eatland.gradle"
profile_installed=false
[[ ! -e "$original" && ! -L "$original" ]]
cleanup() {
  if [[ -f "$original" ]]; then mv -f -- "$original" "$wrapper"; fi
  if [[ $profile_installed == true ]]; then rm -f -- "$profile"; fi
  rm -f -- "$log" "$log.flutter"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP
mv -- "$wrapper" "$original"
export EATLAND_GRADLE_ORIGINAL="$original" EATLAND_GRADLE_LOG="$log" EATLAND_GRADLE_GUARD="$ci/android-gradle.py"
cat > "$wrapper" <<'SH'
#!/bin/sh
exec python3 "$EATLAND_GRADLE_GUARD" "$EATLAND_GRADLE_ORIGINAL" "$EATLAND_GRADLE_LOG" "$@"
SH
chmod +x "$wrapper"
if [[ $PROBE == true ]]; then
  [[ ! -e "$profile" && ! -L "$profile" ]]
  mkdir -p "$HOME/.gradle/init.d"
  profile_installed=true
  cp "$ci/profile.init.gradle" "$profile"
fi
code=0
time flutter build apk --debug --no-pub --dart-define=EATLAND_API_ORIGIN= --verbose "$@" \
  > "$log.flutter" 2>&1 || code=$?
if (( code != 0 )); then
  # With --verbose, Gradle stack traces can push the root cause out of the tail.
  awk '/^\* What went wrong:$/ { section = 1 } /^\* Try:$/ { section = 0 }
       section && ++lines <= 40 { print }' "$log"
  tail -n 100 -- "$log" "$log.flutter"
else
  # Include the retry receipt, if present, without replaying verbose tool output.
  grep -F 'EatLand CI confirmed Maven Central HTTP 429' "$log.flutter" || [[ $? == 1 ]]
  if [[ $PROBE == true ]]; then
    grep 'EATLAND_TIME' "$log"
    grep -Ec 'Downloading |Resource missing|Cached resource' "$log" || [[ $? == 1 ]]
  fi
fi
exit "$code"
